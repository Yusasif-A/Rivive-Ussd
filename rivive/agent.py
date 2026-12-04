"""
Rivive: the voice agent that lays USSD to rest.

One call, three lines (phone network, electricity, bank). Each line is its own
LiveKit Agent with its own tools; the caller moves between them by just saying
what they want, and the conversation carries across the hand-off.

Speech is ElevenLabs on both sides (Scribe STT, ElevenLabs TTS), the LLM is any
LiveKit Inference model, and every model, voice and endpoint is read from
.env (see rivive/config.py).

Run:
    python -m rivive.agent console   # talk to it in the terminal
    python -m rivive.agent dev       # connect to LiveKit Cloud, hot reload
    python -m rivive.agent start     # production worker
"""

from __future__ import annotations

import asyncio
import json
import os
import logging
import re
from dataclasses import dataclass, field

from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    JobProcess,
    RunContext,
    cli,
    function_tool,
    get_job_context,
    inference,
    room_io,
)
from livekit.agents.llm import ChatChunk, ChatContext
from livekit.plugins import elevenlabs, silero

from . import config, prompts
from .guard import ChannelFilter, mentions_forbidden_credential, sanitize_for_tts
from .read_only import ReadOnlyGuard
from .telco_api import InsufficientBalance, NotFound, PermissionDenied, telco
from .utility_api import InsufficientFunds, bank, disco
from .utility_api import NotFound as UNotFound
from .utility_api import PermissionDenied as UPermissionDenied

logger = logging.getLogger("rivive.agent")

settings = config.load()


# ---------------------------------------------------------------------------
# Per-call state, shared by every line the caller visits
# ---------------------------------------------------------------------------


@dataclass
class CallState:
    msisdn: str
    subscriber: dict
    issue: dict | None
    actions: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    handed_to_human: bool = False
    caller_name: str | None = None
    calling_from_affected_line: bool = True
    ui_actions: list[dict] = field(default_factory=list)


async def announce(event: dict) -> None:
    """
    Tell the web client what just happened, so the screen can show which USSD
    code the caller did NOT have to dial. Harmless when nobody is listening
    (console mode, or a phone call over SIP).
    """
    try:
        room = get_job_context().room
        await room.local_participant.publish_data(
            json.dumps(event).encode(), topic="rivive", reliable=True
        )
    except Exception:  # noqa: BLE001 - the UI feed must never break a call
        logger.debug("announce skipped: %s", event)


# ---------------------------------------------------------------------------
# Shared behaviour
# ---------------------------------------------------------------------------


class RiviveLine(Agent):
    """Base for the three lines: output guard, hand-offs, human transfer, hang-up."""

    line = "base"

    def __init__(self, *, instructions: str, chat_ctx: ChatContext | None = None) -> None:
        super().__init__(instructions=instructions, chat_ctx=chat_ctx or ChatContext.empty())
        self.arrived_by_handoff = chat_ctx is not None

    @property
    def state(self) -> CallState:
        return self.session.userdata

    async def on_enter(self) -> None:
        await announce({"type": "line", "line": self.line})
        await self._update_participant_attributes()
        if self.arrived_by_handoff:
            self.session.generate_reply(
                instructions="You have just taken over this call. Carry on with what they asked, without greeting them again."
            )

    async def llm_node(self, chat_ctx, tools, model_settings):
        """Drop the model's reasoning channel before it reaches the transcript or the voice."""
        filt = ChannelFilter()
        async for chunk in Agent.default.llm_node(self, chat_ctx, tools, model_settings):
            if isinstance(chunk, ChatChunk) and chunk.delta and chunk.delta.content:
                chunk.delta.content = filt.feed(chunk.delta.content)
            elif isinstance(chunk, str):
                chunk = filt.feed(chunk)
            yield chunk
        if tail := filt.flush():
            yield tail

    async def tts_node(self, text, model_settings):
        """Sentence-buffer the reply, clean it, and refuse to speak a credential request."""

        async def guarded():
            buffer = ""

            def vet(raw: str) -> str:
                sentence = sanitize_for_tts(raw)
                term = mentions_forbidden_credential(sentence)
                if term is None:
                    return sentence
                logger.error("GUARD BLOCKED %r (asked for %s)", sentence, term)
                self.state.blocked.append(sentence)
                return "Sorry, I should not have asked that. I will never ask for a P I N or a one time code."

            async for chunk in text:
                buffer += chunk
                while (m := re.search(r"[.!?]\s", buffer)) is not None:
                    sentence, buffer = buffer[: m.end()], buffer[m.end() :]
                    if sentence.strip():
                        yield vet(sentence) + " "
            if buffer.strip():
                yield vet(buffer)

        async for frame in Agent.default.tts_node(self, guarded(), model_settings):
            yield frame

    # -- hand-offs -----------------------------------------------------------

    @function_tool()
    async def switch_to_telco(self, ctx: RunContext):
        """Move the caller to the phone network line: airtime, data, recharge, SIM, network problems."""
        if self.line == "telco":
            return "You are already on the phone line. Carry on."
        return build_telco(self.state, chat_ctx=self.chat_ctx)

    @function_tool()
    async def switch_to_electricity(self, ctx: RunContext):
        """Move the caller to the electricity line: prepaid tokens, meter units, light bills, outages."""
        if self.line == "electricity":
            return "You are already on the electricity line. Carry on."
        return build_electricity(self.state, chat_ctx=self.chat_ctx)

    @function_tool()
    async def switch_to_bank(self, ctx: RunContext):
        """Move the caller to the bank line: balance, sending money, cards, fraud."""
        if self.line == "bank":
            return "You are already on the bank line. Carry on."
        return build_bank(self.state, chat_ctx=self.chat_ctx)

    # -- escalation and ending ------------------------------------------------

    @function_tool()
    async def transfer_to_human_agent(self, ctx: RunContext, reason: str) -> str:
        """
        Hand this call to a person. Use for anything on the must-hand-over list,
        a request for a human, distress, or anything you are unsure about.

        Args:
            reason: why, for the person picking it up.
        """
        self.state.handed_to_human = True
        ticket = telco.raise_ticket(
            subscriber_id=self.state.subscriber["subscriberId"],
            summary=f"[{self.line}] Transferred to a person: {reason}",
            actions_taken=list(self.state.actions),
            needs_human=True,
            actor="agent",
        )
        await announce({"type": "human", "line": self.line, "ticket": ticket["ticketId"], "reason": reason})
        logger.info("Human transfer, ticket %s: %s", ticket["ticketId"], reason)
        sim = any(t in reason.lower() for t in ("sim swap", "sim replacement", "new sim"))
        line = prompts.SIM_SWAP_REFUSED if sim else prompts.TRANSFER_TO_HUMAN
        return f"Ticket {ticket['ticketId']} raised. Say this, then stop talking: {line}"

    @function_tool()
    async def end_call(self, ctx: RunContext) -> None:
        """End the call once everything is done and they have said goodbye."""
        logger.info("Ending call. actions=%s", self.state.actions or ["none"])
        await announce({"type": "end"})
        # Let anything already being said finish, then always close with a
        # goodbye: some models call this tool without speaking first, and a
        # call that just drops sounds like a fault.
        await ctx.wait_for_playout()
        handle = self.session.say("Thank you for calling Rivive. Goodbye.", allow_interruptions=False)
        await handle.wait_for_playout()
        try:
            job = get_job_context()
        except RuntimeError:
            return None  # text-only test harness, no room to close
        await job.api.room.delete_room(api.DeleteRoomRequest(room=job.room.name))
        # None: nothing for the LLM to reply to, so it does not speak again.
        return None

    async def _done(self, action: str, ussd: str | None = None, label: str = "") -> None:
        self.state.actions.append(action)
        action_obj = {"action": action, "ussd": ussd, "label": label, "line": self.line}
        self.state.ui_actions.append(action_obj)
        await announce({"type": "action", "line": self.line, "action": action, "ussd": ussd, "label": label})
        await self._update_participant_attributes()

    async def _update_participant_attributes(self) -> None:
        """
        Update participant attributes for watch mode late-join support.
        Stores current line and action history in LiveKit participant attributes.
        """
        try:
            room = get_job_context().room
            line_json = json.dumps(self.line)
            actions_json = json.dumps(self.state.ui_actions)
            await room.local_participant.set_attributes({
                "rivive.line": line_json,
                "rivive.actions": actions_json,
            })
        except Exception as e:
            logger.warning("Failed to update participant attributes: %s", e)


# ---------------------------------------------------------------------------
# Phone network
# ---------------------------------------------------------------------------


class TelcoLine(RiviveLine):
    line = "telco"

    def _sid(self) -> str:
        return self.state.subscriber["subscriberId"]

    @function_tool()
    async def diagnose(self, ctx: RunContext) -> str:
        """Work out what is wrong with the line. Call as soon as they describe a problem."""
        result = telco.diagnose(self._sid())
        parts = [
            f"{f['cause']}: {f['detail']} ({'you can fix this' if f['agentCanFix'] else 'needs a human'})"
            for f in result["findings"]
        ]
        return "Findings, most likely first: " + " | ".join(parts)

    @function_tool()
    async def switch_to_line(self, ctx: RunContext, msisdn: str) -> str:
        """
        Switch to a different subscriber's account for read-only viewing.
        Use when the caller is helping someone else with their line.

        Args:
            msisdn: The phone number of the affected line (e.g., "+2348062345678")

        Returns:
            Confirmation message with subscriber details or error message
        """
        # Normalize phone number (extract digits)
        digits = "".join(c for c in msisdn if c.isdigit())

        # Look up subscriber via telco API
        try:
            new_subscriber = telco.get_subscriber_by_msisdn(msisdn)
        except NotFound:
            return (
                f"I cannot find a subscriber for number ending {digits[-4:]}. "
                "Could you read the number again, in groups?"
            )

        # Update CallState
        self.state.subscriber = new_subscriber
        self.state.issue = None  # Clear old problem context
        self.state.calling_from_affected_line = False  # Enable read-only mode

        # Log the switch
        # No phone numbers in UI events: anyone watching the page would see them.
        logger.info("Switched to line ending %s (read-only)", digits[-4:])

        # Return confirmation
        return (
            f"I can see the account for {new_subscriber['firstName']} "
            f"{new_subscriber['lastName']} on {new_subscriber['network']}. "
            f"I can view the account details but cannot make changes since "
            f"you are not calling from that line."
        )

    @function_tool()
    async def check_balances(self, ctx: RunContext) -> str:
        """Airtime and data balances."""
        airtime = telco.get_airtime_balance(self._sid())
        bundles = telco.get_data_balance(self._sid())
        out = [f"Airtime: {airtime['airtimeBalance']} Naira on {airtime['plan']}."]
        out += [
            f"{b['bundleName']}: {b['remainingGb']} G B left, {b['status'].replace('_', ' ').lower()}."
            for b in bundles
        ] or ["No data bundle on the line."]
        await self._done("checked airtime and data balance", "*310#", "Check balance")
        return " ".join(out)

    @function_tool()
    async def check_recent_transactions(self, ctx: RunContext) -> str:
        """Recent airtime and data transactions, to explain a deduction."""
        rows = telco.get_transactions(self._sid(), last_n=5)
        if not rows:
            return "No recent transactions."
        return " | ".join(
            f"{t['reference']}: {t['amount']} Naira, {t['type'].replace('_', ' ').lower()}, "
            f"'{t['narration']}', {t['status'].replace('_', ' ').lower()}"
            for t in rows
        )

    @function_tool()
    async def restore_paid_bundle(self, ctx: RunContext) -> str:
        """Re-activate a bundle they paid for but never received. No confirmation needed."""
        # Check read-only guard
        allowed, error_msg = ReadOnlyGuard.check_permission(
            "restore_paid_bundle",
            self.state.calling_from_affected_line,
        )
        if not allowed:
            return error_msg
        
        try:
            bundle = telco.retry_bundle_activation(self._sid(), actor="agent")
        except NotFound:
            return "There is no stuck bundle on this line, so this is not the problem."
        except PermissionDenied as exc:
            return f"{exc} Call transfer_to_human_agent."
        await self._done(f"restored {bundle['bundleName']}", "*312#", "Buy data")
        return "Done. Tell them: " + prompts.BUNDLE_RESTORED.format(bundle=bundle["bundleName"])

    @function_tool()
    async def credit_pending_recharge(self, ctx: RunContext) -> str:
        """Credit a recharge they paid for that never reached the line. No confirmation needed."""
        # Check read-only guard
        allowed, error_msg = ReadOnlyGuard.check_permission(
            "credit_pending_recharge",
            self.state.calling_from_affected_line,
        )
        if not allowed:
            return error_msg
        
        try:
            r = telco.credit_pending_recharge(self._sid(), actor="agent")
        except NotFound:
            return "No uncredited recharge on this line. Check recent transactions with them; if still unclear, transfer to a human."
        except PermissionDenied as exc:
            return f"{exc} Call transfer_to_human_agent."
        await self._done(f"credited {r['amount']} Naira recharge", "*311*PIN#", "Load recharge")
        return (
            f"Credited. Their {r['amount']} Naira recharge has gone through; "
            f"balance is now {r['newBalance']} Naira. Reference {r['reference']}."
        )

    @function_tool()
    async def list_data_plans(self, ctx: RunContext) -> str:
        """Data bundles available to buy, with prices."""
        return " | ".join(
            f"{p['planId']}: {p['name']}, {p['price']} Naira, {p['validityDays']} days"
            for p in telco.list_data_plans()
        )

    @function_tool()
    async def buy_data_bundle(self, ctx: RunContext, plan_id: str) -> str:
        """
        Buy a data bundle with airtime. ONLY after saying the plan and exact price
        and hearing a clear yes.

        Args:
            plan_id: e.g. "DP-2".
        """
        # Check read-only guard
        allowed, error_msg = ReadOnlyGuard.check_permission(
            "buy_data_bundle",
            self.state.calling_from_affected_line,
        )
        if not allowed:
            return error_msg
        
        try:
            r = telco.buy_data_bundle(self._sid(), plan_id, actor="agent")
        except InsufficientBalance as exc:
            bal = telco.get_airtime_balance(self._sid())["airtimeBalance"]
            return f"Not enough airtime: {exc} They have {bal} Naira. Offer a cheaper plan. Do not retry."
        except (NotFound, PermissionDenied) as exc:
            return f"That did not work: {exc}"
        await self._done(f"bought {r['plan']} for {r['price']} Naira", "*312#", "Buy data")
        return f"Bought {r['plan']} for {r['price']} Naira. Airtime now {r['newAirtimeBalance']} Naira. Reference {r['reference']}."

    @function_tool()
    async def send_network_settings(self, ctx: RunContext) -> str:
        """Push internet settings to the handset by SMS."""
        # Check read-only guard
        allowed, error_msg = ReadOnlyGuard.check_permission(
            "send_network_settings",
            self.state.calling_from_affected_line,
        )
        if not allowed:
            return error_msg
        
        r = telco.send_network_settings(self._sid(), actor="agent")
        await self._done("sent internet settings", "*406#", "Internet settings")
        return f"Settings sent to the {r['network']} line by S M S. Tell them to save them and restart the phone."


# ---------------------------------------------------------------------------
# Electricity
# ---------------------------------------------------------------------------


class ElectricityLine(RiviveLine):
    line = "electricity"

    @function_tool()
    async def check_meter(self, ctx: RunContext) -> str:
        """Units left, tariff and recent token purchases on the caller's meter."""
        try:
            m = disco.meter_for(self.state.msisdn)
        except UNotFound as exc:
            return f"{exc} Ask for the meter number and call find_meter."
        vends = " | ".join(
            f"{v['reference']}: {v['amount']:,.0f} Naira via {v['channel'].replace('_', ' ').lower()}, "
            f"{v['status'].replace('_', ' ').lower()}"
            for v in m["vends"][:3]
        )
        await self._done("checked meter units", None, "Meter balance")
        return f"{m['unitsRemainingKwh']} units left, band {m['band']}, {m['tariffPerKwh']} Naira per unit. Recent tokens: {vends}"

    @function_tool()
    async def find_meter(self, ctx: RunContext, meter_number: str) -> str:
        """
        Look up a meter by number, when it is not registered to the calling phone.
        Read-only: you may explain what you see but not buy or resend tokens on it.

        Args:
            meter_number: digits as the caller said them.
        """
        try:
            _, m = disco.find_meter(meter_number)
        except UNotFound as exc:
            return f"{exc} Read the number back in groups to check you heard it right."
        return f"Meter {m['meterNumber']} at {m['address']}: {m['unitsRemainingKwh']} units left. Read-only on this call."

    @function_tool()
    async def resend_stuck_token(self, ctx: RunContext) -> str:
        """Deliver a token they paid for that never arrived. No confirmation needed."""
        try:
            v = disco.resend_stuck_token(self.state.msisdn)
        except UNotFound as exc:
            return str(exc)
        await self._done(f"delivered stuck {v['amount']:,.0f} Naira token", None, "Prepaid token")
        return (
            f"Token delivered for the {v['amount']:,.0f} Naira purchase ({v['units']} units). "
            f"Read it out in groups of four, slowly: {v['token']}. Also sent by S M S."
        )

    @function_tool()
    async def buy_token(self, ctx: RunContext, amount_naira: float) -> str:
        """
        Buy a prepaid electricity token, paid from their linked bank account.
        ONLY after saying the amount and hearing a clear yes.

        Args:
            amount_naira: e.g. 5000.
        """
        try:
            balance = bank.account_for(self.state.msisdn)["balance"]
            v = disco.buy_token(self.state.msisdn, amount_naira, balance)
            bank.debit(self.state.msisdn, amount_naira, f"Electricity token {v['reference']}")
        except (UNotFound, UPermissionDenied, InsufficientFunds) as exc:
            return f"That did not work: {exc}"
        await self._done(f"bought {amount_naira:,.0f} Naira electricity token", None, "Prepaid token")
        return (
            f"Bought. {v['units']} units. Token, read in groups of four: {v['token']}. "
            f"Reference {v['reference']}. Also sent by S M S."
        )

    @function_tool()
    async def report_outage(self, ctx: RunContext, description: str) -> str:
        """
        Log a power outage for their address.

        Args:
            description: what they said is happening.
        """
        try:
            t = disco.report_outage(self.state.msisdn, description)
        except UNotFound as exc:
            return str(exc)
        await self._done("reported an outage", None, "Fault report")
        return f"Outage logged, ticket {t['ticketId']}. Tell them the engineers have it and they will get an S M S update."


# ---------------------------------------------------------------------------
# Bank
# ---------------------------------------------------------------------------


class BankLine(RiviveLine):
    line = "bank"

    @function_tool()
    async def check_bank_balance(self, ctx: RunContext) -> str:
        """The caller's account balance."""
        try:
            a = bank.account_for(self.state.msisdn)
        except UNotFound as exc:
            return str(exc)
        await self._done("checked bank balance", "*737*6*1#", "Bank balance")
        return f"Balance is {a['balance']:,.2f} Naira."

    @function_tool()
    async def recent_bank_transactions(self, ctx: RunContext) -> str:
        """The last few transactions on the account."""
        try:
            a = bank.account_for(self.state.msisdn)
        except UNotFound as exc:
            return str(exc)
        return " | ".join(f"{t['narration']}: {t['amount']:,.2f} Naira" for t in a["transactions"][:5])

    @function_tool()
    async def transfer_to_beneficiary(self, ctx: RunContext, who: str, amount_naira: float) -> str:
        """
        Send money to a SAVED beneficiary. ONLY after saying their full name, bank
        and the exact amount, and hearing a clear yes.

        Args:
            who: how the caller referred to them, e.g. "landlord" or "mum".
            amount_naira: e.g. 5000.
        """
        try:
            b = bank.find_beneficiary(self.state.msisdn, who)
            r = bank.transfer(self.state.msisdn, b, amount_naira)
        except UNotFound as exc:
            return f"{exc} New beneficiaries cannot be added by voice; offer a human."
        except (UPermissionDenied, InsufficientFunds) as exc:
            return f"That did not work: {exc}"
        await self._done(f"sent {amount_naira:,.0f} Naira to {b['name']}", "*737*1*Amount*Account#", "Transfer")
        return f"Sent {amount_naira:,.2f} Naira to {b['name']} at {b['bank']}. New balance {r['newBalance']:,.2f} Naira. Reference {r['reference']}."

    @function_tool()
    async def freeze_card(self, ctx: RunContext, reason: str) -> str:
        """
        Freeze the card and block transfers, when they think it is compromised.

        Args:
            reason: what they said.
        """
        try:
            bank.freeze_card(self.state.msisdn, reason)
        except UNotFound as exc:
            return str(exc)
        await self._done("froze the card", "*737*51*74#", "Block card")
        return "Card frozen. Only a person can unfreeze it, after checking who they are."


# ---------------------------------------------------------------------------
# Builders (used both at call start and on hand-off)
# ---------------------------------------------------------------------------


def build_telco(state: CallState, chat_ctx: ChatContext | None = None) -> TelcoLine:
    return TelcoLine(
        instructions=prompts.telco_prompt(
            telco_name=settings.telco_name,
            subscriber=state.subscriber,
            issue=state.issue,
            caller_name=state.caller_name,
        ),
        chat_ctx=chat_ctx,
    )


def build_electricity(state: CallState, chat_ctx: ChatContext | None = None) -> ElectricityLine:
    try:
        meter = disco.meter_for(state.msisdn)
    except UNotFound:
        meter = None
    return ElectricityLine(
        instructions=prompts.electricity_prompt(disco_name=settings.disco_name, meter=meter),
        chat_ctx=chat_ctx,
    )


def build_bank(state: CallState, chat_ctx: ChatContext | None = None) -> BankLine:
    try:
        account = bank.account_for(state.msisdn)
    except UNotFound:
        account = None
    return BankLine(
        instructions=prompts.bank_prompt(bank_name=settings.bank_name, account=account),
        chat_ctx=chat_ctx,
    )


def resolve_caller(metadata: str, participant: rtc.RemoteParticipant | None) -> CallState:
    """
    Who is calling. A phone call over SIP carries caller ID in the participant's
    attributes; the web demo passes a number in job metadata. Anything unknown
    falls back to the demo subscriber, so the call is always answerable.
    """
    data = json.loads(metadata) if metadata else {}
    msisdn = data.get("msisdn", "")
    if not msisdn and participant is not None:
        msisdn = participant.attributes.get("sip.phoneNumber", "")

    if msisdn:
        try:
            sub = telco.get_subscriber_by_msisdn(msisdn)
            return CallState(msisdn=sub["msisdn"], subscriber=sub, issue=None)
        except NotFound:
            logger.warning("Caller ***%s not in demo data; using demo subscriber", msisdn[-4:])

    issue = telco.get_issue(settings.demo_issue_id)
    sub = telco.get_subscriber(issue["subscriberId"])
    return CallState(msisdn=sub["msisdn"], subscriber=sub, issue=issue)


# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=0.4, activation_threshold=0.45)


# Each idle process preloads the VAD model (~150 MB). The framework's production
# default is 8, which does not fit a small container; AGENT_IDLE_PROCESSES sets it.
server = AgentServer(
    setup_fnc=prewarm,
    num_idle_processes=int(os.getenv("AGENT_IDLE_PROCESSES") or 1),
)


@server.rtc_session(agent_name=settings.agent_name)
async def entrypoint(ctx: JobContext) -> None:
    ctx.log_context_fields = {"room": ctx.room.name}
    await ctx.connect()

    participant = None
    try:
        participant = await asyncio.wait_for(ctx.wait_for_participant(), timeout=20)
    except asyncio.TimeoutError:
        logger.warning("No caller after 20s")

    state = resolve_caller(ctx.job.metadata, participant)
    logger.info(
        "RIVIVE CALL room=%s caller=%s %s (%s) issue=%s",
        ctx.room.name,
        state.subscriber["firstName"],
        state.subscriber["lastName"],
        state.subscriber["network"],
        state.issue["issueId"] if state.issue else "none",
    )

    stt_kwargs: dict = {}
    if settings.stt_language:
        stt_kwargs["language_code"] = settings.stt_language
    if settings.stt_keyterms:
        # Bias recognition toward names and Nigerian terms it would otherwise
        # mishear ("Yusuf" came back as "peculiar").
        stt_kwargs["keyterms"] = list(settings.stt_keyterms)
    if settings.stt_model.endswith("_realtime"):
        # The realtime model only finalises a transcript when told to commit,
        # and the session does not send that commit for a streaming STT.
        # Without server-side end-of-speech detection the caller's turn never
        # ends and Rivive never answers. Batch models are segmented by the
        # local VAD instead, so they need none of this.
        stt_kwargs["server_vad"] = {
            "vad_silence_threshold_secs": settings.stt_silence_secs,
            "min_silence_duration_ms": int(settings.stt_silence_secs * 1000),
        }

    session: AgentSession[CallState] = AgentSession(
        userdata=state,
        vad=ctx.proc.userdata["vad"],
        allow_interruptions=True,
        min_interruption_duration=0.6,
        llm=inference.LLM(model=settings.llm_model),
        stt=elevenlabs.STT(
            api_key=settings.elevenlabs_api_key,
            model=settings.stt_model,
            **stt_kwargs,
        ),
        tts=elevenlabs.TTS(
            api_key=settings.elevenlabs_api_key,
            model=settings.tts_model,
            voice_id=settings.tts_voice_id,
        ),
    )

    @session.on("conversation_item_added")
    def _log_turn(ev) -> None:
        item = getattr(ev, "item", None)
        text = (getattr(item, "text_content", None) or "").strip()
        if text:
            who = "caller" if getattr(item, "role", "") == "user" else "rivive"
            logger.info("[%s] %s", who, text[:200])

    input_opts: dict = {}
    if settings.noise_cancellation:
        from livekit.plugins import noise_cancellation

        input_opts["noise_cancellation"] = noise_cancellation.BVC()

    await session.start(
        agent=build_telco(state),
        room=ctx.room,
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(**input_opts),
        ),
    )

    # Not interruptible: line noise would otherwise cut the disclosure off
    # before the caller hears a word.
    await session.say(prompts.OPENING_LINE, allow_interruptions=False)

    async def _log_outcome() -> None:
        logger.info(
            "Call finished. actions=%s human=%s blocked=%d",
            state.actions or ["none"],
            state.handed_to_human,
            len(state.blocked),
        )

    ctx.add_shutdown_callback(_log_outcome)


if __name__ == "__main__":
    cli.run_app(server)
