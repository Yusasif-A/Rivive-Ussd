---
inclusion: auto
---

# Rivive-USSD Project Context

## Project Overview
Rivive-USSD is a Kiroween 2026 hackathon submission built entirely with Kiro IDE.

## Project Purpose
Rivive replaces the painful USSD experience (*737#, *131#) with natural voice conversation.

**The Problem**: Nigerians are forced through cryptic codes like `*737*1*5000*0123456789#`
**The Solution**: Call Rivive and say "Send 5k to my landlord" - done!

## Tech Stack
- Voice Infrastructure: LiveKit + SIP (Twilio)
- Speech-to-Text: Deepgram/Intron (Nigerian English + Pidgin)
- Text-to-Speech: Multi-provider routing
- LLM: OpenAI/Gemma for intent parsing
- Backend: Python + FastAPI
- Mock Services: Simulated bank/telco APIs for demo

## Kiro IDE Features Used
- ✅ Kiro Steering (this file!)
- ✅ Kiro Hooks (automated workflows)
- ✅ Kiro Crew (multi-agent development)
- ✅ Kiro Specs (structured task execution)

## Development Standards
- Write clear, documented code
- Support Nigerian English + Pidgin code-switching
- Implement proper verification flow (security questions)
- Add Halloween/spooky themes where appropriate 🎃
- Never ask for PINs or OTPs (security guard)

## Key Features
1. **Natural Language Understanding**: "Send 5k to my brother" → parsed intent
2. **Contact Memory**: "my landlord" maps to saved contacts/accounts
3. **Confirmation Flow**: Preview action before executing
4. **Multi-service**: Banks (GTBank, Zenith) + Telcos (MTN, Airtel, Glo)
5. **Voice Native**: No typing, no codes, just talk

## Testing Instructions
```bash
# Run the Rivive voice agent
python rivive_agent.py start

# Console test mode (no phone needed)
python rivive_agent.py console
```
