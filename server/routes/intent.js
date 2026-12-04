import express from 'express';
import { parseIntent } from '../services/intentParser.js';

const router = express.Router();

/**
 * 🧠 Parse natural language intent
 * POST /api/intent/parse
 * Body: { text: "Send 5k to my landlord" }
 */
router.post('/parse', async (req, res) => {
  try {
    const { text } = req.body;

    if (!text) {
      return res.status(400).json({ 
        error: '💀 No text to parse! Even ghosts need input.' 
      });
    }

    console.log('🎃 Parsing intent:', text);
    const intent = await parseIntent(text);

    res.json({
      success: true,
      intent,
      spookyMessage: '👻 Intent parsed from beyond the grave...'
    });

  } catch (error) {
    console.error('💀 Intent parsing failed:', error);
    res.status(500).json({ 
      error: 'Something wicked happened during intent parsing',
      details: error.message 
    });
  }
});

export default router;
