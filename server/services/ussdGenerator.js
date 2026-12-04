/**
 * 🔧 Generate USSD codes from intent
 * 
 * This is the REAL magic - converting natural language to cryptic USSD strings!
 */

const USSD_TEMPLATES = {
  // 🏦 GTBank (737)
  gtbank: {
    transfer: (amount, account) => `*737*1*${amount}*${account}#`,
    checkBalance: () => `*737*6*1#`,
    buyAirtime: (amount, phone) => `*737*${amount}*${phone || ''}#`,
  },
  
  // 📱 MTN Nigeria
  mtn: {
    buyData: (amount) => {
      const dataPlans = {
        '1GB': '1',
        '2GB': '2',
        '5GB': '3',
        '10GB': '4'
      };
      return `*131*${dataPlans[amount] || '1'}#`;
    },
    buyAirtime: (amount) => `*555*${amount}#`,
    checkBalance: () => `*556#`,
  },

  // 📱 Airtel Nigeria
  airtel: {
    buyData: (amount) => `*141*${amount}#`,
    buyAirtime: (amount) => `*432*1*${amount}#`,
    checkBalance: () => `*123#`,
  },

  // ⚡ IKEDC (Ikeja Electric - Electricity)
  ikedc: {
    payBill: (amount, meterNumber) => `*541*${meterNumber}*${amount}#`,
    checkBalance: (meterNumber) => `*541*${meterNumber}#`,
  },

  // 🔌 EKEDC (Eko Electric)
  ekedc: {
    payBill: (amount, meterNumber) => `*917*${meterNumber}*${amount}#`,
  }
};

/**
 * 🎃 Main USSD code generator
 */
export function generateUSSDCode(intent, provider) {
  const templates = USSD_TEMPLATES[provider.toLowerCase()];
  
  if (!templates) {
    throw new Error(`💀 Unknown provider: ${provider}. Available: ${Object.keys(USSD_TEMPLATES).join(', ')}`);
  }

  const { action, amount, accountNumber, phoneNumber, recipient, service } = intent;

  try {
    switch (action) {
      case 'transfer':
        if (!templates.transfer) {
          throw new Error(`${provider} doesn't support transfers via USSD`);
        }
        return templates.transfer(amount, accountNumber || '0123456789');

      case 'checkBalance':
        if (!templates.checkBalance) {
          throw new Error(`${provider} doesn't support balance check`);
        }
        return templates.checkBalance();

      case 'buyAirtime':
        if (!templates.buyAirtime) {
          throw new Error(`${provider} doesn't support airtime purchase`);
        }
        return templates.buyAirtime(amount, phoneNumber);

      case 'buyData':
        if (!templates.buyData) {
          throw new Error(`${provider} doesn't support data purchase`);
        }
        return templates.buyData(amount);

      case 'payBill':
        if (!templates.payBill) {
          throw new Error(`${provider} doesn't support bill payment`);
        }
        return templates.payBill(amount, accountNumber || '1234567890');

      default:
        throw new Error(`Unknown action: ${action}`);
    }
  } catch (error) {
    throw new Error(`USSD generation failed: ${error.message}`);
  }
}

/**
 * 📋 Get available providers
 */
export function getAvailableProviders() {
  return Object.keys(USSD_TEMPLATES).map(key => ({
    id: key,
    name: key.toUpperCase(),
    actions: Object.keys(USSD_TEMPLATES[key])
  }));
}
