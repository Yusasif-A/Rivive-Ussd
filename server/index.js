import express from 'express';
import cors from 'cors';
import helmet from 'helmet';
import dotenv from 'dotenv';
import intentRouter from './routes/intent.js';
import ussdRouter from './routes/ussd.js';

dotenv.config();

const app = express();
const PORT = process.env.PORT || 3001;

// 🎃 Spooky middleware
app.use(helmet());
app.use(cors({ origin: process.env.CLIENT_URL || 'http://localhost:3000' }));
app.use(express.json());

// 👻 Haunted logger
app.use((req, res, next) => {
  const spookyEmojis = ['💀', '👻', '🎃', '🧛', '🧟'];
  const emoji = spookyEmojis[Math.floor(Math.random() * spookyEmojis.length)];
  console.log(`${emoji} ${req.method} ${req.path}`);
  next();
});

// Routes
app.use('/api/intent', intentRouter);
app.use('/api/ussd', ussdRouter);

// Health check
app.get('/api/health', (req, res) => {
  res.json({ 
    status: '👻 Alive... barely',
    message: 'Rivive server is haunting port ' + PORT,
    kiroween: true
  });
});

app.listen(PORT, () => {
  console.log(`
  🎃👻🎃👻🎃👻🎃👻🎃👻🎃👻
  
    RIVIVE - Resurrect Dead Tech
    Built with Kiro IDE
    
    Server haunting: http://localhost:${PORT}
    
  🎃👻🎃👻🎃👻🎃👻🎃👻🎃👻
  `);
});
