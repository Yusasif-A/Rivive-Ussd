# 🚀 Rivive - Quick Start Guide

Built with Kiro IDE for Kiroween 2026 🎃

---

## ⚡ 5-Minute Setup

### 1. **Copy Your Credentials**

```bash
# Copy the .env from your sahara-code-switch project
# (It has your LiveKit, OpenAI, Twilio credentials)
```

Or manually edit `.env` with your keys:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `API_KEY` (OpenAI/LLM)
- `DEEPGRAM_API_KEY` or `INTRON_API_KEY` (STT)
- `TWILIO_PHONE_NUMBER` (for real calls)

### 2. **Install Dependencies**

```bash
# If not already installed from sahara-code-switch:
pip install livekit-agents livekit-plugins-openai livekit-plugins-silero
pip install fastapi uvicorn python-dotenv
```

### 3. **Run Tests**

```bash
python test_rivive.py
```

Should see:
```
🎉 All tests passed! Rivive is ready for Kiroween!
```

### 4. **Start the Voice Agent**

**Console Mode** (easiest - no phone needed):
```bash
python rivive_agent.py console
```

**Live Call Mode** (requires LiveKit + phone):
```bash
python rivive_agent.py start
# Then call your Twilio number from a real phone
```

---

## 🎤 Commands to Try

Once connected, say:

### **Money Transfers:**
- "Send 5000 naira to my landlord"
- "Transfer 10k to my brother"
- "Pay Chinedu 2500"

### **Mobile Data:**
- "Buy 2GB data"
- "Get me 5 gig on Airtel"
- "Purchase 1GB for 08012345678"

### **Balance Checks:**
- "Check my bank balance"
- "How much airtime do I have?"
- "What's my balance?"

### **Bill Payments:**
- "Pay IKEDC 10000"
- "Pay my DSTV subscription"
- "Pay 5k for electricity"

### **Pidgin (Code-Switching):**
- "Abeg send 2k to my brother" ✅
- "Buy 2GB for me, my data don finish" ✅
- "Check my balance abeg" ✅

---

## 🎃 Testing for Kiroween Judges

### **Show Kiro IDE Usage:**

1. **Open `.kiro/` folder** - Proves we used Kiro
2. **Show hooks:** `.kiro/hooks/*.json` - Automated workflows
3. **Show steering:** `.kiro/steering/*.md` - Custom instructions
4. **Git history:** Shows all commits made via Kiro

### **Demo the Voice Agent:**

**Script:**
1. Call the agent
2. Say: "Check my balance"
3. Say: "Send 5000 to my landlord"
4. Agent confirms: "I will transfer ₦5,000 to Landlord. Confirm?"
5. Say: "Yes"
6. Agent: "✅ Done! ₦5,000 sent..."

**Contrast with USSD:**
- USSD: `*737*1*5000*0123456789#` (error-prone, cryptic)
- Rivive: "Send 5k to my landlord" (natural, easy)

### **Highlight Halloween Theme:**
- "Resurrecting your transaction from the grave..."
- "The dead tech stays buried"
- Project name: "Resurrect Dead Tech 💀➡️🎤"

---

## 🏆 Kiroween Submission Checklist

- ✅ `.kiro/` folder exists (proves Kiro IDE usage)
- ✅ Hooks configured (automated workflows)
- ✅ Steering files (custom instructions)
- ✅ README mentions Kiro IDE prominently
- ✅ KIROWEEN_SUBMISSION.md filled out
- ✅ Halloween theme integrated
- ✅ Working demo ready
- ✅ Git history shows Kiro usage
- ✅ Tests pass

---

## 📊 Troubleshooting

### **"Module not found" errors**
```bash
# Make sure sahara-code-switch dependencies are installed
cd sahara-code-switch
pip install -r requirements.txt
cd ..
```

### **"LiveKit connection failed"**
- Check `.env` has correct `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- Verify LiveKit server is running

### **"Speech not recognized"**
- Check `STT_PROVIDER` in `.env` (try `deepgram` or `intron`)
- Verify API keys are correct
- Check microphone permissions

### **"Agent doesn't respond"**
- Check LLM config: `LLM`, `MODEL`, `API_KEY` in `.env`
- Verify OpenAI/LLM credits available

---

## 🎥 Recording Your Demo

**Tips for judges:**

1. **Start with the problem:**
   - Show USSD code on screen: `*737*1*5000*0123456789#`
   - "This is what 200M Nigerians deal with daily..."

2. **Show Rivive in action:**
   - Live call demo
   - Natural voice commands
   - Instant results

3. **Show Kiro IDE usage:**
   - Open `.kiro/` folder
   - Show hooks
   - Show code with Kiro IDE

4. **End with impact:**
   - "No more codes. Just talk. 200M+ potential users."

---

## 🤝 Need Help?

**Check these files:**
- `README.md` - Full documentation
- `KIROWEEN_SUBMISSION.md` - Submission details
- `test_rivive.py` - Component tests
- `.kiro/steering/project-context.md` - Project context

**Run diagnostics:**
```bash
python test_rivive.py  # Runs all tests
```

---

**Git commit to the darkness!** 🌑💀

*Built entirely with Kiro IDE. No USSD. Just voice.* 🎤👻
