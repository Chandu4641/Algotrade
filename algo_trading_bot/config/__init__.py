"""
Algo Trading Bot Configuration
================================
Central configuration for NSE/BSE automated trading bot
"""

import os
from pathlib import Path

# Project paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
REPORTS_DIR = BASE_DIR / "reports"

# Create directories if not exist
DATA_DIR.mkdir(exist_ok=True)
LOGS_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)

# ============================================================================
# BROKER CONFIGURATION
# ============================================================================

class BrokerConfig:
    """Broker API configuration"""
    
    # Supported brokers: zerodha, upstox, alice_blue
    ACTIVE_BROKER = "zerodha"  # Change to your broker
    
    # SEBI 2026: Static IP Binding
    # Add allowed IP addresses for the bot to run
    # If empty, no IP restriction is applied
    ALLOWED_IPS = []  # Example: ["192.168.1.100", "10.0.0.50"]
    
    # SEBI 2026: API Rate Limits
    MAX_ORDERS_PER_SECOND = 10
    MAX_API_CALLS_PER_MINUTE = 100
    
    # Zerodha Kite Configuration
    ZERODHA = {
        "api_key": os.getenv("ZERODHA_API_KEY", ""),
        "api_secret": os.getenv("ZERODHA_API_SECRET", ""),
        "password": os.getenv("ZERODHA_PASSWORD", ""),
        "totp_secret": os.getenv("ZERODHA_TOTP_SECRET", ""),  # For 2FA
        "user_id": os.getenv("ZERODHA_USER_ID", ""),
    }
    
    # Upstox Configuration
    UPSTOX = {
        "api_key": os.getenv("UPSTOX_API_KEY", ""),
        "api_secret": os.getenv("UPSTOX_API_SECRET", ""),
        "user_id": os.getenv("UPSTOX_USER_ID", ""),
    }
    
    # Alice Blue Configuration
    ALICE_BLUE = {
        "api_key": os.getenv("ALICE_BLUE_API_KEY", ""),
        "user_id": os.getenv("ALICE_BLUE_USER_ID", ""),
        "password": os.getenv("ALICE_BLUE_PASSWORD", ""),
    }

# ============================================================================
# TRADING CONFIGURATION
# ============================================================================

class TradingConfig:
    """Trading parameters and settings"""
    
    # Trading mode: paper (simulation) or live
    TRADING_MODE = "paper"  # Set to "live" for real trading
    
    # Exchanges
    NSE = "NSE"
    BSE = "BSE"
    NFO = "NFO"  # NSE Futures & Options
    BFO = "BFO"  # BSE Futures & Options
    MCX = "MCX"  # Multi Commodity Exchange
    
    # Trading sessions (IST timezone)
    MARKET_OPEN_TIME = "09:15"  # Market open
    MARKET_CLOSE_TIME = "15:30"  # Market close for equity
    FNO_CLOSE_TIME = "15:30"  # F&O close time
    
    # Order settings
    ORDER_TYPE = "MIS"  # MIS (Intraday), CNC (Delivery), NRML (F&O)
    PRODUCT_TYPE = "INTRADAY"  # Intraday trading
    VARIETY = "regular"  # regular, amo, after_market_order
    
    # Default quantity settings
    DEFAULT_QUANTITY = 1
    MIN_ORDER_VALUE = 500  # Minimum order value in INR
    
    # Trading instruments - stocks and derivatives
    # Add your trading symbols here
    STOCKS = [
        "RELIANCE", "TCS", "INFY", "HDFCBANK", "ICICIBANK",
        "SBIN", "BHARTIARTL", "HINDUNILVR", "KOTAKBANK", "LT"
    ]
    
    # Derivatives (Nifty, Banknifty, etc.)
    DERIVATIVES = [
        "NIFTY", "BANKNIFTY", "FINNIFTY", "SENSEX"
    ]
    
    # Trading strategy settings
    STRATEGY = "momentum"  # momentum, mean_reversion, breakout
    TIMEFRAME = "5min"  # 1min, 5min, 15min, 1hour
    LOOKBACK_PERIODS = 20  # For indicator calculation

# ============================================================================
# RISK MANAGEMENT CONFIGURATION
# ============================================================================

class RiskConfig:
    """Risk management parameters - STRICT ENFORCEMENT"""
    
    # Capital settings
    INITIAL_CAPITAL = 100000  # Initial capital in INR
    USE_MAX_CAPITAL = True  # Use maximum available capital
    
    # Maximum loss cap - 15% of invested capital
    MAX_DAILY_LOSS_PERCENT = 15.0  # Maximum 40% loss per day
    MAX_DRAWDOWN_PERCENT = 40.0  # Maximum drawdown from peak
    
    # Profit target - must exceed invested capital
    DAILY_PROFIT_TARGET_PERCENT = 0.5  # Minimum 0.5% profit target
    
    # Position sizing
    MAX_POSITION_SIZE_PERCENT = 10.0  # Max 10% of capital per trade
    MAX_POSITIONS = 5  # Maximum number of concurrent positions
    MAX_DAILY_TRADES = 10  # Maximum trades per day
    
    # Stop loss and take profit (in percentage)
    STOP_LOSS_PERCENT = 1.0  # 1% stop loss
    TARGET_PROFIT_PERCENT = 2.0  # 2% target profit
    
    # Trailing stop settings
    ENABLE_TRAILING_STOP = True
    TRAILING_STOP_PERCENT = 0.5  # 0.5% trailing stop
    
    # Risk per trade
    MAX_RISK_PER_TRADE_PERCENT = 2.0  # Max 2% risk per trade
    
    # Circuit limits
    UPPER_CIRCUIT_LIMIT = 5.0  # Upper circuit limit %
    LOWER_CIRCUIT_LIMIT = 5.0  # Lower circuit limit %

# ============================================================================
# REPORTING CONFIGURATION
# ============================================================================

class ReportingConfig:
    """Reporting and logging settings"""
    
    # Directories
    REPORTS_DIR = BASE_DIR / "reports"
    
    # Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_LEVEL = "INFO"
    
    # Report formats
    EXPORT_CSV = True
    EXPORT_JSON = True
    EXPORT_HTML = True
    
    # Report frequency
    DAILY_REPORT = True
    WEEKLY_REPORT = True
    MONTHLY_REPORT = True
    
    # Metrics to track
    TRACK_METRICS = [
        "total_trades",
        "winning_trades",
        "losing_trades",
        "win_rate",
        "avg_profit",
        "avg_loss",
        "profit_factor",
        "max_drawdown",
        "sharpe_ratio",
        "total_pnl"
    ]

# ============================================================================
# SCHEDULING CONFIGURATION
# ============================================================================

class SchedulerConfig:
    """Automation scheduling settings"""
    
    # Market hours (IST)
    MARKET_START_HOUR = 9
    MARKET_START_MINUTE = 15
    MARKET_END_HOUR = 15
    MARKET_END_MINUTE = 25  # Close 5 mins before market close
    
    # Pre-market checks
    PRE_MARKET_CHECK = True
    PRE_MARKET_TIME = "09:00"
    
    # Post-market operations
    POST_MARKET_SQUARE_OFF = True
    POST_MARKET_TIME = "15:25"  # Square off 5 mins before close
    
    # Run frequency
    CHECK_INTERVAL_SECONDS = 60  # Check every 60 seconds
    PRICE_UPDATE_INTERVAL = 5  # Update prices every 5 seconds

# ============================================================================
# DATABASE CONFIGURATION
# ============================================================================

class DatabaseConfig:
    """Database settings for trade history and portfolio"""
    
    # Use SQLite for simplicity
    DB_PATH = DATA_DIR / "trading_bot.db"
    
    # Tables
    TABLE_TRADES = "trades"
    TABLE_POSITIONS = "positions"
    TABLE_ORDERS = "orders"
    TABLE_PORTFOLIO = "portfolio"
    TABLE_DAILY_SUMMARY = "daily_summary"

# ============================================================================
# NOTIFICATION CONFIGURATION
# ============================================================================

class NotificationConfig:
    """Alert and notification settings"""
    
    # Enable notifications
    ENABLE_NOTIFICATIONS = True
    
    # Notification methods: email, sms, telegram, console
    NOTIFICATION_METHODS = ["console", "telegram"]
    
    # Telegram settings
    TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
    
    # Email settings
    EMAIL_ENABLED = False
    EMAIL_SMTP = os.getenv("EMAIL_SMTP", "smtp.gmail.com")
    EMAIL_PORT = 587
    EMAIL_USER = os.getenv("EMAIL_USER", "")
    EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
    EMAIL_TO = os.getenv("EMAIL_TO", "")
    
    # Alert thresholds
    ALERT_ON_TRADE = True
    ALERT_ON_ERROR = True
    ALERT_ON_LOSS_THRESHOLD = True
    ALERT_ON_PROFIT_TARGET = True






































































