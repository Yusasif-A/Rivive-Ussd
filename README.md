# Rivive

**USSD is dead. Just talk.**

Rivive is a voice agent that replaces USSD codes for Nigerian telcos,
electricity companies and banks. Instead of `*312#`, then 1, then 3, then
"session expired", you call one number and say *"I recharged two thousand
Naira and it never showed up"* — in English, Pidgin, or a mix of both. Rivive
looks at the account, fixes what it can, and says what it did.

Kiroween 2026 · Category: **Resurrection**

## Why USSD

USSD is how most Nigerians check a balance, buy data, pay for light and send
money. It works on every phone and needs no data — that is why it survived.
But it is a memory test: nested menus, codes that differ by network and bank,
120-second timeouts, and no way to say what is actually wrong. When a recharge
does not land, USSD has no menu option for "you took my money".

Rivive keeps what made USSD last — **any phone, no data, one number** — and
replaces the menu with a conversation.

## What it does

One call, three lines. The caller moves between them just by asking.

| Line | Rivive can do it on the call | Old way |
|---|---|---|
| Phone network | Diagnose a fault, check airtime and data, credit a recharge that never landed, restore a paid bundle, buy data, send internet settings | `*310#`, `*312#`, `*311*PIN#`, `*406#` |
| Electricity | Check meter units, deliver a token that was paid for but never arrived, buy a token, report an outage | Vendor queue / app |
| Bank | Balance, recent transactions, send money to a saved beneficiary, freeze a card | `*737*6*1#`, `*737*1*Amt*Acct#`, `*737*51*74#` |

**Where it stops.** Rivive never asks for a PIN, OTP, password, CVV, card
number or BVN, and an output guard blocks the sentence if the model ever tries.
Anything irreversible — SIM swap, refunds, unfreezing a card, new
beneficiaries, transfers above the voice cap — is handed to a person with a
ticket that records what was already done. The simulated APIs enforce this:
those operations raise `PermissionDenied` when the agent calls them.

## How it works

```
 Phone (SIP) ─┐                                   ┌─ ElevenLabs Scribe (STT)
              ├─ LiveKit Cloud ── Rivive worker ──┼─ LLM (LiveKit Inference)
 Browser ─────┘                    │              └─ ElevenLabs TTS
                                   ├─ TelcoLine ┐
                                   ├─ ElectricityLine ├─ hand-offs share one call state
                                   └─ BankLine ┘
```

- `rivive/agent.py` — the LiveKit worker. Each line is its own `Agent` with
  its own tools; switching lines is a LiveKit agent hand-off that carries the
  conversation across.
- `rivive/guard.py` — strips the LLM's reasoning-channel markup from the token
  stream before it can be spoken, and blocks credential requests.
- `rivive/telco_api.py`, `rivive/utility_api.py` — simulated telco, DisCo and
  bank with an explicit agent-allowed / human-only boundary.
- `rivive/prompts.py`, `rivive/code_switching.py` — prompts, including the
  rule that the agent mirrors English, Pidgin, or the mix the caller used.
- `web/` — the browser call page and a token server. The page shows the live
  transcript and a "USSD graveyard": each code gets a tombstone when Rivive
  does that job by voice.

All endpoints, model names and voice IDs come from `.env`; none are in code.

## Run it

Requires Python 3.11+, a LiveKit Cloud project, an ElevenLabs API key and an
LLM access through LiveKit Inference (`LIVEKIT_LLM_MODEL`).

```bash
pip install -r requirements.txt
cp .env.example .env        # fill in every value

python -m pytest test_rivive.py -q      # 23 tests, no network needed

python rivive_agent.py console          # talk to it in the terminal
python rivive_agent.py dev              # connect to LiveKit Cloud
python -m uvicorn web.server:app --port 8787   # then open http://localhost:8787
```

**Phone calls:** point a LiveKit SIP dispatch rule at the same `AGENT_NAME`.
Callers whose number is not in the demo data are attached to the demo account
(`RIVIVE_DEMO_ISSUE`), so any phone can try it.

### Things to try

- "I recharged two thousand Naira from my bank app and it never showed."
- "Abeg buy me five thousand Naira light."
- "How much I get for my account? Send five thousand give my landlord."
- "I want to do SIM swap." — it will refuse and hand over.

All data is simulated; nothing real is charged.

## Built with Kiro

The `.kiro/` directory holds the steering documents and agent hooks used while
building Rivive.

<!-- Your Kiro write-up goes here: which Kiro features you used and how
     (steering, hooks, specs, IDE/CLI), as the submission form asks. -->

## License

MIT — see [LICENSE](LICENSE).
