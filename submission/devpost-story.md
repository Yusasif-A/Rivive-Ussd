## Inspiration

In Nigeria, help still comes as a code. To buy data you dial `*312#`, wait for "USSD code running…", read a wall of nine numbered options, type a digit, and wait again. If your recharge never arrived, there is no menu option for that at all.

USSD was standardised in the 1990s, and it survived because it works on any phone, with no data. That still matters: Nigeria has about 180 million active mobile lines (NCC, Dec 2025), Nigerians ran around 670 million USSD transactions in 2025 (CBN Annual Report), and roughly 4 in 10 phone connections are still on basic 2G phones.

We wanted to keep what made USSD last (any phone, no data, one number) and bury the part everyone hates: the menus. That is our entry for the **Resurrection** category: dead tech, brought back as a voice.

## What it does

Rivive is a voice agent you reach with a normal phone call. You say what you need, in English, Pidgin or a mix, and it acts on the account during the call.

One number covers three lines, and the caller moves between them just by asking:

- **Phone line:** credits a recharge that was paid but never arrived, restores a paid bundle, checks airtime and data, buys data, and sends internet settings.
- **Electricity:** delivers a prepaid token that was paid for but never came, buys a token, checks meter units, and reports an outage.
- **Bank:** checks the balance, sends money to a saved beneficiary such as "my landlord", and freezes a card.

Safety is built into the code, not just the prompt:

- Rivive never asks for a PIN, OTP, password, CVV or BVN. An output guard blocks the sentence if the model ever tries.
- It confirms the caller is on the affected line. If they are calling about someone else's number, that account becomes read-only, and this is enforced in code.
- Anything irreversible goes to a human with a ticket: SIM swaps, refunds, unfreezing a card, or transfers above the voice limit.
- Money only moves when a tool runs. The agent cannot claim it did something it did not do.

A companion web page, the **USSD graveyard**, can watch a live phone call. Each time Rivive does a job by voice, the USSD code you would have dialled gets a tombstone: `*311*PIN#`, `*312#`, `*737*1*Amt*Acct#`…

## How we built it

- **Kiro** drove the build. Steering docs gave Kiro the Nigerian telecom and banking context and the Kiroween theme. Agent hooks ran checks on every saved file and before commits. New features were built **spec-first**: caller identity with the affected-line check, and the live "watch phone call" mode. Each one started as `requirements.md`, then `design.md`, then `tasks.md` in `.kiro/specs/`, before any code.
- **LiveKit Agents** run the call. A real US phone number dispatches inbound calls to the agent over SIP, and the browser joins the same way. Each of the three lines is its own LiveKit agent with its own tools, and they hand off to each other mid-call while keeping the conversation.
- **ElevenLabs** does both directions of speech: Scribe for speech-to-text on phone-quality audio, and a Nigerian-accented ElevenLabs voice for replies, which start in about half a second.
- **LiveKit Inference** serves the LLM that chooses which tool to call (GPT-4.1 mini by default, set in `.env`), billed to the same LiveKit project.
- **Python** for the agent and simulated telco, electricity and bank systems, each with a hard line between what the agent may do and what only a human may do. **FastAPI** serves the web page and LiveKit tokens.
- Every model, voice and endpoint comes from `.env`. Nothing is hard-coded.

## Challenges we ran into

- **Phone audio is hard.** The realtime speech model turned "This is Yusuf speaking" into "That's peculiar, Yusuf" on a real call. We tested models on phone-quality audio and switched to ElevenLabs Scribe v2, which got every test sentence right, Pidgin included ("e never enter my line").
- **The caller's turn never ended.** With streaming speech-to-text, the transcript was never finalised, so the agent heard the caller but never replied. We fixed it by letting the speech engine detect the end of speech.
- **The model claimed fixes it had not made.** Once, it said "I have credited your ₦2,000" without calling the tool. We added a hard rule that nothing counts as done unless a tool returned success, and re-tested until the tool fired every time.
- **Reasoning text leaking into speech.** The model emits hidden "thinking" markup. We strip it from the token stream before it can be spoken, even when the markers arrive split across chunks.
- **Reviewing generated code.** Kiro's spec output was solid, but a few bugs only showed up in a live call, such as a LiveKit method name that does not exist. Running real end-to-end calls was the only way to catch them.

## Accomplishments that we're proud of

- A real phone call to a real number: a caller says "I recharged two thousand naira and it never showed", and the ₦2,000 is credited during the call.
- It works in Pidgin as well as English, and answers in the caller's style.
- Safety rules enforced in code, not left to the prompt.
- The live USSD graveyard: you watch the old codes get buried as the call happens.
- Spec-driven features in `.kiro/specs/`, built and then tested on a live call.

## What we learned

- Voice agents live or die on speech recognition with real accents on real phone lines. Lab audio hides the problem.
- An LLM should only describe outcomes a tool returned. The tools must be the source of truth for money.
- Spec-first with Kiro made features predictable: requirements, then design, then tasks. Reviewing the spec before any code caught mistakes early, such as a plan that would have overwritten an existing security file.
- USSD's real strength was never the menus. It was reach. Voice keeps the reach.

## What's next for Revive USSD

- **A Nigerian phone number**, connected to LiveKit over a SIP trunk, so callers dial a local number instead of an international one.
- **Real integrations:** telco top-up and bundle APIs, prepaid meter vending, and bank APIs in place of the simulators.
- **More languages:** Yoruba, Hausa and Igbo alongside English and Pidgin.
- **Proper caller verification**, such as a call-back or a one-time voice check, before larger transfers.
- **Pilots** with a telco care line and an electricity distribution company, where "my recharge or token never came" is the most common complaint.
