# NSE/BSE Algo Trading Bot

A fully automated algorithmic trading bot for Indian stock markets (NSE/BSE) with broker integration, risk management, and comprehensive reporting.

## Features

### 1. Broker Integration
- **Zerodha Kite** - Full support for Kite Connect API
- **Upstox** - Support for Upstox Pro API
- **Alice Blue** - Support for Alice Blue API

### 2. Trading Capabilities
- Intraday (MIS) trading in stocks
- Derivatives trading (NIFTY, BANKNIFTY, FINNIFTY, SENSEX)
- Multiple strategies: Momentum, Breakout, Mean Reversion

### 3. Risk Management (Strict Enforcement)
- **Max Daily Loss**: 40% of invested capital
- **Profit Target**: Exceeds invested capital
- **Dynamic Position Sizing**: Based on account balance
- Stop loss and take profit per trade
- Trailing stop loss
- Maximum concurrent positions (5)
- Maximum daily trades (10)

### 4. Automated Operations
- Automatic market hours detection
- Pre-market scanning
- Real-time signal generation
- Automatic position square-off before market close
- Daily reset at market open

### 5. Portfolio Tracking & Reporting
- Trade history with P&L
- Daily, weekly, monthly reports
- CSV and JSON export
- HTML report generation
- Win rate, profit factor, Sharpe ratio

### 6. Notifications
- Console notifications
- Telegram alerts
- Email notifications (optional)

## Installation

```bash
# Clone or download the project

# Install dependencies
pip install -r requirements.txt
```

## Configuration

### Environment Variables

Create environment variables for your broker:

```bash
# Zerodha
export ZERODHA_API_KEY="your_api_key"
export ZERODHA_API_SECRET="your_api_secret"
export ZERODHA_TOTP_SECRET="your_totp_secret"

# Upstox
export UPSTOX_API_KEY="your_api_key"
export UPSTOX_API_SECRET="your_api_secret"

# Telegram (optional)
export TELEGRAM_BOT_TOKEN="your_bot_token"
export TELEGRAM_CHAT_ID="your_chat_id"
```

### Configuration File

Edit `config/__init__.py` to customize:

```python
class BrokerConfig:
    ACTIVE_BROKER = "zerodha"  # Change broker

class RiskConfig:
    INITIAL_CAPITAL = 100000  # Your capital
    MAX_DAILY_LOSS_PERCENT = 40.0  # Max 40% loss

class TradingConfig:
    STOCKS = ["RELIANCE", "TCS", "INFY", ...]  # Your watchlist
```

## Usage

### Basic Usage (Paper Trading)

```bash
cd algo_trading_bot
python -m algo_trading_bot
```

### Live Trading

```bash
python -m algo_trading_bot --mode live
```

### Custom Broker

```bash
python -m algo_trading_bot --broker upstox
```

### Custom Capital

```bash
python -m algo_trading_bot --capital 500000
```

### Custom Stock List

```bash
python -m algo_trading_bot --stocks RELIANCE TCS HDFCBANK
```

## Command Line Options

| Option | Description | Default |
|--------|-------------|---------|
| `--mode` | Trading mode (paper/live) | paper |
| `--broker` | Broker (zerodha/upstox/alice_blue) | zerodha |
| `--capital` | Initial capital in INR | 100000 |
| `--max-loss` | Max daily loss % | 40 |
| `--log-level` | Logging level | INFO |
| `--stocks` | Stock symbols to trade | (from config) |

## Project Structure

```
algo_trading_bot/
├── __main__.py           # Entry point
├── bot.py                # Main bot class
├── config/
│   └── __init__.py       # Configuration
├── brokers/
│   ├── __init__.py
│   ├── base.py          # Base broker class
│   ├── zerodha.py       # Zerodha implementation
│   ├── upstox.py        # Upstox implementation
│   └── alice_blue.py    # Alice Blue implementation
├── trading/
│   ├── __init__.py
│   ├── engine.py        # Trading engine
│   ├── strategy.py      # Trading strategies
│   └── signals.py       # Signal generator
├── risk/
│   ├── __init__.py
│   ├── manager.py       # Risk manager
│   └── position_sizer.py # Position sizing
├── reporting/
│   ├── __init__.py
│   ├── portfolio.py      # Portfolio tracker
│   └── reports.py       # Report generator
├── utils/
│   ├── __init__.py
│   ├── logger.py        # Logging setup
│   └── notifications.py # Notification manager
├── data/                 # Data storage
├── logs/                 # Log files
├── reports/             # Generated reports
└── requirements.txt     # Dependencies
```

## Risk Management Rules

The bot enforces strict risk management:

1. **Maximum Daily Loss**: 40% of capital
   - If daily P&L drops below -40%, trading halts
   
2. **Profit Target**: Exceeds invested capital
   - Bot continues until target achieved

3. **Position Sizing**:
   - Max 10% of capital per trade
   - Risk per trade: 2% of capital
   
4. **Stop Loss**: 1% per trade
5. **Target Profit**: 2% per trade
6. **Trailing Stop**: 0.5%

## Daily Workflow

1. **Pre-Market (09:00)**
   - System checks market status
   - Initializes for trading day

2. **Market Open (09:15)**
   - Daily counters reset
   - Pre-market scan runs
   - Trading begins

3. **During Market Hours**
   - Signal scanning every 60 seconds
   - Position monitoring every 5 seconds
   - Exit condition checks

4. **Before Market Close (15:25)**
   - All positions squared off
   - Daily P&L calculated

5. **Post-Market**
   - Reports generated
   - Data exported

## Important Notes

1. **Paper Trading First**: Always test in paper mode first
2. **Capital Protection**: The 40% loss cap is strict - bot will halt
3. **Manual Intervention**: Use Ctrl+C to stop anytime
4. **Data Persistence**: Trades are saved to CSV/JSON

## Disclaimer

This software is for educational purposes. Trading stocks and derivatives involves substantial risk. Always use proper risk management and never trade with money you cannot afford to lose.

## License

MIT License
