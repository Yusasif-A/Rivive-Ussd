import express from 'express';
import { generateUSSDCode } from '../services/ussdGenerator.js';
import { simulateUSSDResponse } from '../services/ussdSimulator.js';

const router = express.Router();

/**
 * 🔧 Generate USSD code from parsed intent
 * POST /api/ussd/generate
 * Body: { intent: {...}, provider: "gtbank" }
 */
router.post('/generate', async (req, res) => {
  try {
    const { intent, provider } = req.body;

    if (!intent || !provider) {
      return res.status(400).json({ 
        error: '💀 Missing intent or provider' 
      });
    }

    const ussdCode = generateUSSDCode(intent, provider);

    res.json({
      success: true,
      ussdCode,
      preview: `📱 Dial: ${ussdCode}`,
      spookyMessage: '🎃 USSD code summoned from the crypt!'
    });

  } catch (error) {
    console.error('💀 USSD generation failed:', error);
    res.status(500).json({ 
      error: 'Failed to generate USSD code',
      details: error.message 
    });
  }
});

/**
 * 🎭 Simulate USSD session response
 * POST /api/ussd/simulate
 * Body: { ussdCode: "*737*1*5000*0123456789#", provider: "gtbank" }
 */
router.post('/simulate', async (req, res) => {
  try {
    const { ussdCode, provider } = req.body;

    const simulation = simulateUSSDResponse(ussdCode, provider);

    res.json({
      success: true,
      simulation,
      spookyMessage: '👻 Simulated from the spirit realm...'
    });

  } catch (error) {
    console.error('💀 USSD simulation failed:', error);
    res.status(500).json({ 
      error: 'Simulation haunted by errors',
      details: error.message 
    });
  }
});

export default router;
