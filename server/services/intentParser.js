import OpenAI from 'openai';
import dotenv from 'dotenv';

dotenv.config();

const openai = new OpenAI({
  apiKey: process.env.OPENAI_API_KEY
});

/**
 * 🧠 Parse natural language (English + Pidgin) into structured intent
 * 
 * Examples:
 * - "Send 5k to my landlord" → { action: "transfer", amount: 5000, recipient: "landlord" }
 * - "Buy 2GB data" → { action: "buyData", amount: "2GB" }
 * - "Abeg check my balance" → { action: "checkBalance" }
 */
export async function parseIntent(text) {
  const prompt = `
You are a Nigerian fintech assistant. Parse this natural language request into structured JSON.

Understand both English and Nigerian Pidgin English.

Request: "${text}"

Extract:
- action: transfer | checkBalance | buyAirtime | buyData | payBill
- amount: number (convert "5k" to 5000, "2GB" to "2GB")
- recipient: string or null
- accountNumber: string or null
- phoneNumber: string or null
- service: string (for bills: "electricity", "tv", etc)

Return ONLY valid JSON, no explanation.

Example outputs:
{"action":"transfer","amount":5000,"recipient":"landlord","accountNumber":null}
{"action":"buyData","amount":"2GB","phoneNumber":null}
{"action":"checkBalance","amount":null}
`;

  try {
    const response = await openai.chat.completions.create({
      model: 'gpt-4',
      messages: [
        { role: 'system', content: 'You are a JSON parser for Nigerian financial transactions. Output only valid JSON.' },
        { role: 'user', content: prompt }
      ],
      temperature: 0.3,
      max_tokens: 200
    });

    const content = response.choices[0].message.content.trim();
    const intent = JSON.parse(content);

    return {
      ...intent,
      originalText: text,
      confidence: 0.95 // Mock confidence score
    };

  } catch (error) {
    console.error('💀 OpenAI parsing error:', error);
    
    // Fallback: simple keyword matching for demo
    return fallbackParser(text);
  }
}

/**
 * 🧟 Zombie fallback parser (keyword matching)
 */
function fallbackParser(text) {
  const lower = text.toLowerCase();
  
  // Transfer patterns
  if (lower.includes('send') || lower.includes('transfer')) {
    const amountMatch = text.match(/(\d+)(k|000)?/);
    const amount = amountMatch ? (
      amountMatch[2] === 'k' ? parseInt(amountMatch[1]) * 1000 : parseInt(amountMatch[1])
    ) : null;

    return {
      action: 'transfer',
      amount,
      recipient: 'Unknown',
      originalText: text,
      confidence: 0.6,
      fallback: true
    };
  }

  // Balance check
  if (lower.includes('balance') || lower.includes('check')) {
    return {
      action: 'checkBalance',
      originalText: text,
      confidence: 0.8,
      fallback: true
    };
  }

  // Data purchase
  if (lower.includes('data') || lower.includes('gb')) {
    const dataMatch = text.match(/(\d+)\s*(gb|mb)/i);
    return {
      action: 'buyData',
      amount: dataMatch ? dataMatch[0] : '1GB',
      originalText: text,
      confidence: 0.7,
      fallback: true
    };
  }

  // Airtime
  if (lower.includes('airtime') || lower.includes('recharge')) {
    const amountMatch = text.match(/(\d+)/);
    return {
      action: 'buyAirtime',
      amount: amountMatch ? parseInt(amountMatch[1]) : 100,
      originalText: text,
      confidence: 0.7,
      fallback: true
    };
  }

  // Unknown
  return {
    action: 'unknown',
    originalText: text,
    confidence: 0.1,
    fallback: true,
    error: 'Could not parse intent'
  };
}
