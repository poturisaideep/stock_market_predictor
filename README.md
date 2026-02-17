# Automated Swing Trading Bot for Angel One

A semi-automated swing trading system implementing the **Quality Pullback** strategy (inspired by Mark Minervini and Benjamin Graham) for the Indian stock market using Angel One SmartAPI.

![Strategy](https://img.shields.io/badge/Strategy-Quality%20Pullback-blue)
![Market](https://img.shields.io/badge/Market-NSE%20India-green)
![Risk](https://img.shields.io/badge/Risk-Managed-orange)

## 🎯 Overview

This bot is designed for student traders with limited capital (₹5,000-₹10,000) who want to implement a systematic, low-risk swing trading approach. It combines technical and fundamental analysis to identify high-probability pullback opportunities in trending stocks.

### Key Features

- **Quality Pullback Strategy**: Buy strong stocks on dips, sell on bounces
- **Semi-Automated**: You approve every trade before execution
- **Risk-Managed**: Position sizing, stop losses, and emergency kill switch
- **Comprehensive Logging**: Track every signal and trade
- **Market Hours Enforcement**: Only trades during NSE hours (09:15-15:30)

## 📋 Prerequisites

### 1. Angel One Account Setup

1. **Open an Angel One trading account** at [angelone.in](https://www.angelone.in/)
2. **Register for SmartAPI access**:
   - Go to [smartapi.angelbroking.com](https://smartapi.angelbroking.com/)
   - Complete API registration
   - Get your API Key and Client ID
3. **Enable TOTP** in the Angel One mobile app:
   - Settings → Security → TOTP
   - Save the TOTP secret key

### 2. System Requirements

- **Python**: 3.8 or higher
- **Operating System**: macOS, Linux, or Windows
- **Internet**: Stable connection required

## 🚀 Installation

### Step 1: Clone/Navigate to Project

```bash
cd /Users/saideep/Documents/StockMarket_Predictor
```

### Step 2: Create Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate  # On macOS/Linux
# OR
venv\Scripts\activate  # On Windows
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Configure API Credentials

1. Copy the example environment file:
```bash
cp .env.example .env
```

2. Edit `.env` and add your credentials:
```bash
# Open with your preferred editor
nano .env
```

3. Fill in your Angel One credentials:
```env
ANGEL_CLIENT_ID=A123456           # Your Angel One Client ID
ANGEL_API_KEY=your_api_key_here   # Your API Key from SmartAPI
ANGEL_PASSWORD=your_password       # Your Angel One password
ANGEL_TOTP_SECRET=your_totp_secret # TOTP secret from Angel One app
INITIAL_CAPITAL=10000              # Your starting capital
```

## 📊 Trading Strategy

### Quality Pullback Strategy

The bot looks for **strong stocks experiencing temporary weakness** (pullbacks) and buys them with strict risk management.

#### Buy Signals (All 3 conditions must be met)

| Condition | Requirement | Purpose |
|-----------|-------------|---------|
| **Trend Filter** | Price > 200-day SMA | Only buy stocks in uptrends |
| **Pullback Filter** | RSI < 35 | Stock is oversold/dipping |
| **Volume Confirmation** | Volume > 1.1x 5-day avg | Institutional interest |

#### Sell Signals (Any 1 condition triggers exit)

| Exit Type | Trigger | Purpose |
|-----------|---------|---------|
| **Take Profit** | +10% gain | Lock in profits |
| **Stop Loss** | -3% loss | Limit losses |
| **Indicator Exit** | RSI > 75 | Stock overbought |

### Risk Management

- **Safety First Rule**: 
  - Position Size = `min(Available Cash * 0.25, ₹2,500)`
  - Ensures you never invest more than ₹2,500 per trade
- **Brokerage Buffer**: Automatically subtracts ₹40 from trade amount before calculating quantity
- **Risk-Reward**: Minimum 3:1 reward-to-risk ratio required
- **Emergency Kill Switch**: Closes all positions if daily loss exceeds 5%
- **Semi-Automated**: You approve every trade before execution

## 🎮 Usage

The bot has 4 operating modes:

### 1. Scan Mode (Recommended for beginners)

Scan for trading opportunities across the **Broad Market (Nifty 500 + Penny Stocks)** without executing any trades.

```bash
python main.py --scan
```

**Use this to**:
- Check what signals the bot is generating
- Review opportunities outside market hours
- Validate the strategy before live trading

### 2. Monitor Mode

Monitor **existing positions only** and suggest exits.

```bash
python main.py --monitor
```

**Use this to**:
- Track your open positions
- Get sell signal alerts
- Check daily P&L

### 3. Trading Mode (Live Trading)

**Full automated trading** - scans for signals, monitors positions, and executes trades (with your approval).

```bash
python main.py --run
```

**Requirements**:
- Can only run during market hours (09:15-15:30 IST)
- You must approve each trade manually

**Workflow**:
1. Bot scans Nifty Midcap 100 for buy signals
2. Validates signals against risk rules
3. Shows you a trade alert with all details
4. Waits for your approval (y/n)
5. Executes approved trades via Angel One API
6. Monitors positions for exit signals
7. Repeats the cycle

### 4. Emergency Exit

**Immediately close all positions** at market price.

```bash
python main.py --emergency
```

**Use this for**:
- Market crashes
- Unexpected volatility
- Personal emergencies

## 📱 Trade Alert Example

When a buy signal is found, you'll see:

```
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🎯 TRADE ALERT - BUY SIGNAL
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Symbol: INFY.NS
Current Price: ₹1,500.00

Technical Indicators:
  • SMA(200): ₹1,450.00 ✅
  • RSI(14): 32.50 (Oversold)
  • Volume: 1.15x avg (Surge)

Position Details:
  • Quantity: 1 share(s)
  • Investment: ₹1,500.00 (15% of capital)

Exit Levels:
  • Stop Loss: ₹1,455.00 (-3%)
  • Take Profit: ₹1,650.00 (+10%)

Risk Analysis:
  • Risk: ₹45.00
  • Reward: ₹150.00
  • R:R Ratio: 1:3.3 ✅

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Approve this trade? (y/n): _
```

## 📁 Project Structure

```
StockMarket_Predictor/
├── main.py              # Main bot orchestrator
├── scanner.py           # Market scanning & signal generation
├── trader.py            # Angel One API integration
├── risk_manager.py      # Position sizing & risk validation
├── utils.py             # Utility functions
├── config.py            # Configuration parameters
├── logger_config.py     # Logging setup
├── requirements.txt     # Python dependencies
├── .env                 # API credentials (DO NOT COMMIT)
├── .env.example         # Credentials template
├── .gitignore          # Git ignore rules
└── logs/               # Trading logs (auto-created)
    ├── trading_YYYY-MM-DD.log
    ├── signals_YYYY-MM-DD.log
    └── errors_YYYY-MM-DD.log
```

## 🔧 Configuration

You can customize the strategy by editing `config.py`:

```python
# Technical Indicators
SMA_PERIOD = 200          # Trend filter period
RSI_OVERSOLD = 35         # Buy threshold
RSI_OVERBOUGHT = 75       # Sell threshold

# Risk Management
MAX_POSITION_PERCENT = 0.25  # 25% per trade
MAX_POSITIONS = 4            # Max simultaneous positions
TAKE_PROFIT_PERCENT = 0.10   # 10% profit target
STOP_LOSS_PERCENT = 0.03     # 3% stop loss

# Emergency Controls
MAX_DAILY_LOSS_PERCENT = 0.05  # 5% kill switch
```

## 📊 Monitoring & Logs

### Log Files

All activities are logged to the `logs/` directory:

- **`trading_YYYY-MM-DD.log`**: All trades and position updates
- **`signals_YYYY-MM-DD.log`**: All buy/sell signals (even non-executed)
- **`errors_YYYY-MM-DD.log`**: Errors and exceptions

### Example Log Entry

```
2026-02-11 10:30:45 - signals - INFO - BUY SIGNAL | INFY.NS @ ₹1500.00 | Price > SMA(200), RSI < 35, Volume Surge | SMA_200: 1450.00 | RSI: 32.50 | Volume_Ratio: 1.15x
2026-02-11 10:31:20 - trading - INFO - BUY EXECUTED | INFY.NS | Qty: 1 @ ₹1500.00 | Order ID: 210211000123456
```

## ⚠️ Important Safety Notes

### Risk Warnings

> [!CAUTION]
> **This is real money trading!** Start with small amounts and never invest more than you can afford to lose.

> [!WARNING]
> - **No guarantee of profits**: Past performance doesn't indicate future results
> - **Market risk**: Stock markets are inherently risky
> - **API failures**: Network/API errors can occur
> - **Data delays**: yfinance may have data lags

### Best Practices

1. **Start with scan mode** for 1-2 weeks to understand the signals
2. **Begin with minimum capital** (₹5,000)
3. **Review logs daily** to learn from trades
4. **Don't override risk rules** - they protect you
5. **Keep emergency fund** - don't invest rent/tuition money
6. **Stay disciplined** - let the strategy work

### Emergency Procedures

If something goes wrong:

1. **Emergency Exit**: `python main.py --emergency`
2. **Check Angel One app**: Verify positions manually
3. **Review logs**: Check `logs/errors_*.log`
4. **Contact support**: Angel One customer support

## 🐛 Troubleshooting

### Authentication Failed

**Problem**: Can't login to Angel One

**Solutions**:
- Verify credentials in `.env` file
- Check TOTP secret is correct (32-character code)
- Ensure API access is enabled on Angel One
- Try regenerating API key

### No Signals Found

**Problem**: Scanner finds no buy signals

**Reasons**:
- Market may be overbought (no stocks with RSI < 35)
- All stocks below 200-day SMA (bearish market)
- Low volume day

**This is normal** - some days have no opportunities!

### Import Errors

**Problem**: `ModuleNotFoundError`

**Solution**:
```bash
# Ensure virtual environment is activated
source venv/bin/activate

# Reinstall dependencies
pip install -r requirements.txt
```

### Market Hours Error

**Problem**: "Trading only allowed during market hours"

**Solution**:
- Use `--scan` mode outside market hours
- Check system time is correct (IST)
- Market hours: 09:15-15:30, Monday-Friday

## 📚 Additional Resources

- **Angel One SmartAPI Docs**: [smartapi.angelbroking.com/docs](https://smartapi.angelbroking.com/docs)
- **Mark Minervini's SEPA**: Book on trend template trading
- **Benjamin Graham's Principles**: Value investing fundamentals
- **NSE India**: [nseindia.com](https://www.nseindia.com/)

## 📝 License

This project is for educational purposes. Use at your own risk.

## 🤝 Support

For questions or issues:
1. Check the troubleshooting section
2. Review log files in `logs/`
3. Consult Angel One SmartAPI documentation

---

**Disclaimer**: This trading bot is provided as-is for educational purposes. Trading stocks involves substantial risk of loss. The creator is not responsible for any financial losses incurred. Always do your own research and consult a financial advisor before trading.
