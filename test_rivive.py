"""
Tests for the parts of Rivive that must hold whatever the LLM does:
the output guard, the reasoning-channel filter, and the line between what the
agent may do and what only a person may do.

    python -m pytest test_rivive.py -q

No network, no API keys: these import only the pure modules.
"""

import pytest

from rivive.guard import ChannelFilter, mentions_forbidden_credential, sanitize_for_tts
from rivive.read_only import READ_TOOLS, WRITE_TOOLS, ReadOnlyGuard
from rivive.telco_api import NotFound, PermissionDenied, SimulatedTelcoAPI
from rivive.utility_api import (
    InsufficientFunds,
    SimulatedBank,
    SimulatedDisco,
)
from rivive.utility_api import PermissionDenied as UPermissionDenied

CALLER = "+2348031234567"


# --- credential guard -------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Please tell me your PIN.",
        "Can you read out your P I N?",
        "What is your B V N?",
        "Kindly give me the OTP we sent.",
    ],
)
def test_guard_blocks_requests_for_secrets(text):
    assert mentions_forbidden_credential(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "I will never ask for your PIN.",
        "Your airtime balance is four hundred and fifty Naira.",
        "Do not share your OTP with anyone.",
    ],
)
def test_guard_allows_warnings_and_ordinary_speech(text):
    assert mentions_forbidden_credential(text) is None


def test_sanitize_strips_markdown():
    assert sanitize_for_tts("**Done.** Your `token` is ready") == "Done. Your is ready"


# --- reasoning channel filter ----------------------------------------------

OPEN, CLOSE = "<|channel>", "<channel|>"


def _run(text: str, step: int) -> str:
    f = ChannelFilter()
    out = "".join(f.feed(text[i : i + step]) for i in range(0, len(text), step))
    return out + f.flush()


@pytest.mark.parametrize("step", [1, 2, 3, 7, 50])
def test_filter_drops_reasoning_split_across_chunks(step):
    text = f"{OPEN}thought The user wants a refund. I should transfer.{CLOSE}Let me connect you."
    assert _run(text, step) == "Let me connect you."


def test_filter_handles_server_stripped_opener():
    assert _run(f"thought\n{CLOSE}Done. Token sent.", 3) == "Done. Token sent."


def test_filter_leaves_plain_replies_alone():
    assert _run("Thanks, Yusuf. Anything else?", 4) == "Thanks, Yusuf. Anything else?"


# --- telco: what the agent may and may not do --------------------------------


def test_stuck_recharge_is_credited_once():
    telco = SimulatedTelcoAPI()
    sub = telco.get_subscriber_by_msisdn(CALLER)["subscriberId"]
    before = float(telco.get_airtime_balance(sub)["airtimeBalance"])
    result = telco.credit_pending_recharge(sub, actor="agent")
    assert float(result["newBalance"]) == before + 2000
    with pytest.raises(Exception):
        telco.credit_pending_recharge(sub, actor="agent")


@pytest.mark.parametrize("op", ["sim_swap", "refund_transaction", "unbar_line"])
def test_agent_can_never_do_human_only_telco_ops(op):
    telco = SimulatedTelcoAPI()
    with pytest.raises(PermissionDenied):
        if op == "refund_transaction":
            telco.refund_transaction("TXN-5021", actor="agent")
        else:
            getattr(telco, op)("SUB-200001", actor="agent")


# --- electricity --------------------------------------------------------------


def test_stuck_token_is_delivered():
    disco = SimulatedDisco()
    vend = disco.resend_stuck_token(CALLER)
    assert vend["status"] == "DELIVERED" and len(vend["token"].replace("-", "")) == 20


def test_token_purchase_respects_funds_and_minimum():
    disco = SimulatedDisco()
    with pytest.raises(InsufficientFunds):
        disco.buy_token(CALLER, 5000, funding_balance=100)
    with pytest.raises(UPermissionDenied):
        disco.buy_token(CALLER, 500, funding_balance=100_000)


# --- bank ---------------------------------------------------------------------


def test_transfer_to_saved_beneficiary_debits_balance():
    bank = SimulatedBank()
    start = bank.account_for(CALLER)["balance"]
    landlord = bank.find_beneficiary(CALLER, "landlord")
    result = bank.transfer(CALLER, landlord, 5000)
    assert result["newBalance"] == start - 5000


def test_voice_transfer_cap_and_frozen_account():
    bank = SimulatedBank()
    mum = bank.find_beneficiary(CALLER, "mum")
    with pytest.raises(UPermissionDenied):
        bank.transfer(CALLER, mum, 1_000_000)
    bank.freeze_card(CALLER, "lost phone")
    with pytest.raises(UPermissionDenied):
        bank.transfer(CALLER, mum, 1000)


# --- read-only guard (cross-line assistance) ----------------------------------


@pytest.mark.parametrize("tool", WRITE_TOOLS)
def test_guard_blocks_all_write_tools_in_readonly_mode(tool):
    """WRITE_TOOLS must be blocked when calling_from_affected_line = False"""
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=False)
    assert allowed is False
    assert error is not None
    assert "cannot" in error.lower()


@pytest.mark.parametrize("tool", READ_TOOLS)
def test_guard_allows_all_read_tools_always(tool):
    """READ_TOOLS must be allowed in both modes"""
    # Normal mode
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=True)
    assert allowed is True
    assert error is None

    # Read-only mode
    allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=False)
    assert allowed is True
    assert error is None


def test_guard_allows_everything_when_on_affected_line():
    """When calling_from_affected_line=True, all tools allowed"""
    for tool in WRITE_TOOLS | READ_TOOLS:
        allowed, error = ReadOnlyGuard.check_permission(tool, calling_from_affected_line=True)
        assert allowed is True
        assert error is None


def test_guard_allows_unknown_tools_by_default():
    """Unknown tools (hand-offs, end_call, etc.) are allowed"""
    allowed, error = ReadOnlyGuard.check_permission("transfer_to_human_agent", calling_from_affected_line=False)
    assert allowed is True
    assert error is None

    allowed, error = ReadOnlyGuard.check_permission("end_call", calling_from_affected_line=False)
    assert allowed is True
    assert error is None


def test_switch_to_line_updates_state():
    """Successful line switch must update subscriber"""
    telco = SimulatedTelcoAPI()

    # Original subscriber
    original_sub = telco.get_subscriber_by_msisdn(CALLER)
    assert original_sub["subscriberId"] == "SUB-200001"

    # Switch to different line
    new_msisdn = "+2348062345678"
    new_sub = telco.get_subscriber_by_msisdn(new_msisdn)
    assert new_sub["subscriberId"] == "SUB-200002"
    assert new_sub["firstName"] == "Chiamaka"


def test_switch_to_line_fails_gracefully():
    """Failed line switch should raise NotFound"""
    telco = SimulatedTelcoAPI()

    with pytest.raises(NotFound):
        telco.get_subscriber_by_msisdn("+2349999999999")

