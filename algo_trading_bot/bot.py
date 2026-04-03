"""
Algo Trading Bot
================
Main trading bot that orchestrates all components
"""

import logging
import time
from typing import Optional, Dict, List, Any
from datetime import datetime, time as dt_time, date
import threading
import signal
import sys
import os
from pathlib import Path

# Web Dashboard
try:
    from web_dashboard import start_dashboard_server, dashboard_data as web_dashboard_data
    WEB_DASHBOARD_AVAILABLE = True
except ImportError:
    WEB_DASHBOARD_AVAILABLE = False
    web_dashboard_data = None

# Handle imports for both module and direct execution
if __name__ == "__main__" or not __package__:
    # Running as script - add parent to path
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from brokers import get_broker, BaseBroker
    from config import BrokerConfig, TradingConfig, RiskConfig, SchedulerConfig, ReportingConfig
    from trading import TradingEngine, SignalGenerator, HybridSignalGenerator
    from risk import RiskManager, PositionSizer
    from reporting import PortfolioTracker, ReportGenerator
    from utils import setup_logging, NotificationManager
    from utils.database import Database, StateManager, get_database
else:
    # Running as module
    from .brokers import get_broker, BaseBroker
    from .config import BrokerConfig, TradingConfig, RiskConfig, SchedulerConfig, ReportingConfig
    from .trading import TradingEngine, SignalGenerator, HybridSignalGenerator
    from .risk import RiskManager, PositionSizer
    from .reporting import PortfolioTracker, ReportGenerator
    from .utils import setup_logging, NotificationManager
    from .utils.database import Database, StateManager, get_database

import socket

try:
    import fcntl
    import struct
    HAS_FCNTL = True
except ImportError:
    # fcntl not available on Windows
    HAS_FCNTL = False


class AlgoTradingBot:
    """
    Main Algo Trading Bot
    Integrates broker, trading engine, risk management, and reporting
    """
    
    # Strategy IDs for SEBI 2026 compliance
    STRATEGY_IDS = {
        "momentum": "STRAT_MOM_001",
        "breakout": "STRAT_BRK_001",
        "mean_reversion": "STRAT_MEAN_001",
        "hybrid": "STRAT_HYB_001"
    }
    
    def __init__(self, 
                 broker_name: str = "zerodha",
                 trading_mode: str = "paper",
                 config_override: dict = None):
        """
        Initialize the trading bot
        
        Args:
            broker_name: Broker to use (zerodha, upstox, alice_blue)
            trading_mode: paper or live
            config_override: Optional configuration overrides
        """
        # Setup logging
        self.logger = logging.getLogger("TradingBot")
        
        # Setup environment: create directories and initialize database
        self.setup_environment()
        
        # Load configurations
        self.broker_config = BrokerConfig()
        self.trading_config = TradingConfig()
        self.risk_config = RiskConfig()
        self.scheduler_config = SchedulerConfig()
        self.reporting_config = ReportingConfig()
        
        # Apply overrides
        if config_override:
            self._apply_config_overrides(config_override)
        
        # Set trading mode
        self.trading_mode = trading_mode
        self.trading_config.TRADING_MODE = trading_mode
        
        # Initialize database and state manager
        self.db: Optional[Database] = None
        self.state_manager: Optional[StateManager] = None
        
        # Initialize components (will be set in start())
        self.broker: Optional[BaseBroker] = None
        self.trading_engine: Optional[TradingEngine] = None
        self.signal_generator: Optional[SignalGenerator] = None
        self.hybrid_signal_generator: Optional[HybridSignalGenerator] = None
        self.risk_manager: Optional[RiskManager] = None
        self.position_sizer: Optional[PositionSizer] = None
        self.portfolio_tracker: Optional[PortfolioTracker] = None
        self.report_generator: Optional[ReportGenerator] = None
        self.notifier: Optional[NotificationManager] = None
        
        # Pre-open data
        self.historical_data: Dict[str, List] = {}
        self.ml_predictions: Dict[str, Any] = {}
        self.daily_signals: List[Dict] = []
        
        # State
        self.is_running = False
        self.is_market_open = False
        self.last_trade_time = None
        self.current_date = date.today()
        
        # Trading instruments
        self.stocks = self.trading_config.STOCKS
        self.derivatives = self.trading_config.DERIVATIVES
        
        # Setup signal handlers
        self._setup_signal_handlers()
        
        # Import Path for self_heal
        from pathlib import Path
        
        # Kill switch file path
        self.kill_switch_file = Path(__file__).parent / "data" / "killswitch.trigger"
    
    def setup_environment(self):
        """
        Setup environment: create directories and initialize database
        Uses os.makedirs for directory creation
        """
        # Get base directory
        base_dir = os.path.dirname(os.path.abspath(__file__))
        
        # Define required directories
        required_dirs = [
            os.path.join(base_dir, "data"),
            os.path.join(base_dir, "logs"),
            os.path.join(base_dir, "reports")
        ]
        
        # Create missing directories using os.makedirs
        for dir_path in required_dirs:
            if not os.path.exists(dir_path):
                try:
                    os.makedirs(dir_path, exist_ok=True)
                    self.logger.info(f"Created directory: {dir_path}")
                except Exception as e:
                    self.logger.error(f"Failed to create directory {dir_path}: {e}")
        
        # Initialize blank trading_bot.db in /data folder
        db_path = os.path.join(base_dir, "data", "trading_bot.db")
        if not os.path.exists(db_path):
            try:
                # Create empty database file
                import sqlite3
                conn = sqlite3.connect(db_path)
                conn.close()
                self.logger.info(f"Created database: {db_path}")
            except Exception as e:
                self.logger.error(f"Failed to create database {db_path}: {e}")
    
    def self_heal(self):
        """
        Self-heal: Create missing directories and files
        Required for SEBI compliance - proper logging and data retention
        """
        from pathlib import Path
        
        # Get base directory
        base_dir = Path(__file__).parent
        
        # Required directories
        required_dirs = [
            base_dir / "data",
            base_dir / "logs",
            base_dir / "reports"
        ]
        
        # Create missing directories
        for dir_path in required_dirs:
            try:
                dir_path.mkdir(parents=True, exist_ok=True)
                self.logger.debug(f"Verified directory: {dir_path}")
            except Exception as e:
                self.logger.error(f"Failed to create directory {dir_path}: {e}")
            except Exception as e:
                self.logger.error(f"Failed to create directory {dir_path}: {e}")
        
        # Create kill switch file if configured
        try:
            kill_switch_path = base_dir / "data" / "killswitch.trigger"
            if not kill_switch_path.exists():
                kill_switch_path.touch()
                self.logger.info(f"Created kill switch file: {kill_switch_path}")
        except Exception as e:
            self.logger.error(f"Failed to create kill switch file: {e}")
    
    def _check_static_ip_binding(self) -> bool:
        """
        SEBI 2026: Static IP Binding check
        Verify the bot is running from an allowed IP address
        """
        # Get allowed IPs from config
        allowed_ips = getattr(self.broker_config, 'ALLOWED_IPS', [])
        
        if not allowed_ips:
            # No IP restriction configured - allow all
            return True
        
        try:
            # Get current IP (simplified - in production, use proper IP detection)
            current_ip = self._get_local_ip()
            
            if current_ip in allowed_ips:
                self.logger.info(f"IP check passed: {current_ip}")
                return True
            else:
                self.logger.error(f"IP check failed: {current_ip} not in {allowed_ips}")
                return False
        except Exception as e:
            self.logger.error(f"IP binding check error: {e}")
            return False
    
    def _get_local_ip(self) -> str:
        """Get local IP address"""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"
    
    def _check_kill_switch(self) -> bool:
        """
        Check if kill switch is triggered (file-based or database)
        SEBI 2026: Emergency stop mechanism
        """
        # Check database kill switch
        if self.db and self.db.check_kill_switch():
            info = self.db.get_kill_switch_info()
            self.logger.critical(f"Kill switch triggered via DB: {info}")
            return True
        
        # Check file-based kill switch
        if self.kill_switch_file:
            try:
                kill_file = Path(self.kill_switch_file)
                if kill_file.exists():
                    # Read trigger reason if any
                    content = kill_file.read_text().strip()
                    if content:
                        self.logger.critical(f"Kill switch triggered via file: {content}")
                    else:
                        self.logger.critical("Kill switch triggered via file")
                    return True
            except Exception as e:
                self.logger.error(f"Error checking kill switch file: {e}")
        
        return False
    
    def _trigger_kill_switch(self, reason: str = "manual"):
        """
        Trigger kill switch - close all positions and stop bot
        SEBI 2026: Emergency stop mechanism
        """
        self.logger.critical(f"TRIGGERING KILL SWITCH: {reason}")
        
        # Close all positions immediately
        self._emergency_square_off()
        
        # Update database
        if self.db:
            self.db.trigger_kill_switch(reason, "bot")
        
        # Stop the bot
        self.is_running = False
        
        # Notify
        if self.notifier:
            self.notifier.notify_error(f"KILL SWITCH TRIGGERED: {reason}")
    
    def _emergency_square_off(self):
        """Emergency square off all positions immediately"""
        self.logger.warning("EMERGENCY SQUARE OFF - Closing all positions")
        
        if self.trading_engine:
            results = self.trading_engine.square_off_all()
            self.logger.info(f"Emergency square off results: {results}")
    
    def _get_current_strategy_id(self) -> str:
        """Get current strategy ID for order tagging"""
        strategy_name = self.trading_config.STRATEGY
        return self.STRATEGY_IDS.get(strategy_name, "STRAT_DEFAULT_001")
    
    def get_state(self) -> Dict:
        """Get current bot state for external API"""
        return {
            "is_running": self.is_running,
            "is_market_open": self.is_market_open,
            "capital": self.risk_manager.current_capital if self.risk_manager else 0,
            "daily_pnl": self.trading_engine.daily_pnl if self.trading_engine else 0,
            "open_positions": len(self.trading_engine.open_trades) if self.trading_engine else 0,
            "current_time": datetime.now().isoformat(),
            "kill_switch_active": self.db.check_kill_switch() if self.db else False
        }
        
    def _apply_config_overrides(self, overrides: dict):
        """Apply configuration overrides"""
        if "broker" in overrides:
            self.broker_config.ACTIVE_BROKER = overrides["broker"]
        if "capital" in overrides:
            self.risk_config.INITIAL_CAPITAL = overrides["capital"]
        if "max_loss" in overrides:
            self.risk_config.MAX_DAILY_LOSS_PERCENT = overrides["max_loss"]
        if "stocks" in overrides:
            self.trading_config.STOCKS = overrides["stocks"]
            
    def _setup_signal_handlers(self):
        """Setup graceful shutdown handlers"""
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info("Shutdown signal received")
        self.stop()
        sys.exit(0)
    
    def initialize(self) -> bool:
        """
        Initialize all bot components
        
        Returns:
            True if initialization successful
        """
        self.logger.info("Initializing Algo Trading Bot...")
        
        # SEBI 2026: Static IP Binding check
        if not self._check_static_ip_binding():
            self.logger.error("Static IP Binding check failed - aborting")
            return False
        
        # Initialize database
        try:
            self.db = get_database()
            self.state_manager = StateManager(self.db)
            
            # Check if kill switch was triggered
            if self.db.check_kill_switch():
                info = self.db.get_kill_switch_info()
                self.logger.critical(f"Bot cannot start - Kill switch is active: {info}")
                return False
            
            # Try to recover from last session
            saved_state = self.state_manager.load_state()
            if saved_state.get('has_active_trades') or saved_state.get('positions'):
                self.logger.warning(f"Recovery: Found {len(saved_state.get('positions', []))} active positions from previous session")
        except Exception as e:
            self.logger.error(f"Database initialization failed: {e}")
            return False
        
        # Get broker config
        broker_name = self.broker_config.ACTIVE_BROKER.lower()
        
        if broker_name == "zerodha":
            broker_config = self.broker_config.ZERODHA
        elif broker_name == "upstox":
            broker_config = self.broker_config.UPSTOX
        elif broker_name == "alice_blue":
            broker_config = self.broker_config.ALICE_BLUE
        else:
            self.logger.error(f"Unknown broker: {broker_name}")
            return False
        
        # Create broker instance
        self.broker = get_broker(broker_name, broker_config)
        
        # Connect to broker
        if not self.broker.connect():
            self.logger.error("Failed to connect to broker")
            return False
        
        # CRITICAL: Recover open positions from broker on restart
        # Check if any Rs.5000 trades are still open in broker account
        self._recover_open_positions_from_broker()
        
        # Authenticate (if required)
        if hasattr(self.broker, 'authenticate'):
            # For live trading, you'd need proper authentication
            # For now, this would require a request token
            self.logger.info("Broker connection established")
        
        # Initialize trading engine
        self.trading_engine = TradingEngine(
            self.broker,
            self.trading_config,
            self.risk_config
        )
        
        # Recover positions from database if any
        if saved_state.get('positions'):
            self._recover_positions(saved_state['positions'])
        
        # Initialize risk manager
        self.risk_manager = RiskManager(self.broker, self.risk_config)
        
        # Recover capital from saved state
        if saved_state.get('current_capital'):
            self.risk_manager.current_capital = saved_state['current_capital']
        
        # Initialize position sizer
        self.position_sizer = PositionSizer(self.broker, self.risk_config)
        
        # Initialize signal generator
        self.signal_generator = SignalGenerator(self.broker)
        
        # Initialize hybrid signal generator (Rule + ML)
        self.hybrid_signal_generator = HybridSignalGenerator(self.broker)
        
        # Initialize portfolio tracker
        self.portfolio_tracker = PortfolioTracker(self.broker, self.reporting_config)
        self.portfolio_tracker.initialize(self.risk_config.INITIAL_CAPITAL)
        
        # Initialize report generator
        self.report_generator = ReportGenerator(self.portfolio_tracker)
        
        # Initialize notifier
        self.notifier = NotificationManager()
        
        # Start auto-save thread
        self._start_state_auto_save()
        
        self.logger.info("Bot initialization complete")
        return True
    
    def _recover_positions(self, positions: List[Dict]):
        """Recover positions from database on restart"""
        self.logger.info(f"Recovering {len(positions)} positions from database")
        
        for pos in positions:
            try:
                # Recreate trade in trading engine
                from trading.engine import Trade, TradeSignal
                
                signal = TradeSignal.BUY if pos.get('signal') == 'BUY' else TradeSignal.SELL
                
                trade = Trade(
                    symbol=pos.get('symbol', ''),
                    exchange=pos.get('exchange', 'NSE'),
                    signal=signal,
                    quantity=pos.get('quantity', 0),
                    entry_price=pos.get('average_price', 0),
                    entry_time=datetime.fromisoformat(pos.get('entry_time', datetime.now().isoformat())),
                    stop_loss=pos.get('stop_loss', 0),
                    target=pos.get('target', 0),
                    status="OPEN"
                )
                
                self.trading_engine.open_trades[trade.symbol] = trade
                self.logger.info(f"Recovered position: {trade.symbol} x {trade.quantity}")
            except Exception as e:
                self.logger.error(f"Failed to recover position: {e}")
    
    def _recover_open_positions_from_broker(self):
        """
        CRITICAL: On restart, check broker for any open positions
        that may have been executed while bot was offline
        Compares broker positions with database
        """
        self.logger.info("Checking broker for open positions...")
        
        try:
            # Get positions from broker
            if not hasattr(self.broker, 'get_positions'):
                self.logger.warning("Broker doesn't support get_positions")
                return
            
            broker_positions = self.broker.get_positions()
            
            if not broker_positions:
                self.logger.info("No open positions in broker account")
                return
            
            self.logger.info(f"Found {len(broker_positions)} positions in broker")
            
            # Get database positions
            db_positions = []
            if self.db:
                db_positions = self.db.get_active_positions()
            
            db_symbols = {p['symbol'] for p in db_positions}
            
            # Check for new positions in broker not in database
            for pos in broker_positions:
                symbol = pos.symbol
                quantity = pos.quantity
                avg_price = pos.average_price
                
                # Check if this is a new position (not in database)
                if symbol not in db_symbols:
                    self.logger.warning(f"NEW POSITION DETECTED: {symbol} x {quantity} @ Rs.{avg_price}")
                    
                    # Check if it's a Rs.5000 trade
                    trade_value = avg_price * quantity
                    if trade_value <= 6000:  # Approximately Rs.5000
                        self.logger.warning(f"Rs.5000 trade detected: {symbol}")
                    
                    # Add to trading engine
                    from trading.engine import Trade, TradeSignal
                    trade = Trade(
                        symbol=symbol,
                        exchange=pos.exchange if hasattr(pos, 'exchange') else "NSE",
                        signal=TradeSignal.BUY,  # Assume long
                        quantity=quantity,
                        entry_price=avg_price,
                        entry_time=datetime.now(),
                        status="OPEN"
                    )
                    self.trading_engine.open_trades[symbol] = trade
                    
                    # Save to database
                    if self.db:
                        from utils.database import PositionRecord
                        self.db.save_position(PositionRecord(
                            symbol=symbol,
                            exchange=pos.exchange if hasattr(pos, 'exchange') else "NSE",
                            quantity=quantity,
                            average_price=avg_price,
                            current_price=avg_price,
                            pnl=0,
                            pnl_percent=0,
                            product_type=pos.product_type if hasattr(pos, 'product_type') else "MIS",
                            signal="BUY",
                            entry_time=datetime.now().isoformat(),
                            stop_loss=0,
                            target=0,
                            is_active=True
                        ))
            
            # Check for positions closed in broker but still open in database
            for db_pos in db_positions:
                if db_pos['symbol'] not in [p.symbol for p in broker_positions]:
                    self.logger.info(f"Position closed externally: {db_pos['symbol']}")
                    # Update database
                    if self.db:
                        self.db.close_position(
                            db_pos['symbol'], 
                            db_pos.get('current_price', 0), 
                            "BROKER_RECOVERY"
                        )
            
            self.logger.info("Broker position recovery complete")
            
        except Exception as e:
            self.logger.error(f"Error recovering broker positions: {e}")
    
    def _start_state_auto_save(self):
        """Start auto-save thread for state persistence"""
        def get_state():
            return {
                'positions': [
                    {
                        'symbol': trade.symbol,
                        'exchange': trade.exchange,
                        'quantity': trade.quantity,
                        'average_price': trade.entry_price,
                        'current_price': trade.exit_price or trade.entry_price,
                        'pnl': trade.pnl,
                        'pnl_percent': trade.pnl_percent,
                        'product_type': 'MIS',
                        'signal': trade.signal.value,
                        'entry_time': trade.entry_time.isoformat(),
                        'stop_loss': trade.stop_loss,
                        'target': trade.target,
                        'is_active': trade.status == "OPEN"
                    }
                    for trade in self.trading_engine.open_trades.values()
                ] if self.trading_engine else [],
                'current_capital': self.risk_manager.current_capital if self.risk_manager else 0,
                'daily_pnl': self.trading_engine.daily_pnl if self.trading_engine else 0,
                'daily_trades': self.trading_engine.daily_trades if self.trading_engine else 0,
                'initial_capital': self.risk_manager.initial_capital if self.risk_manager else 0,
                'total_pnl': (self.risk_manager.current_capital - self.risk_manager.initial_capital) if self.risk_manager else 0,
                'winning_trades': len([t for t in self.trading_engine.trade_history if t.pnl > 0]) if self.trading_engine else 0,
                'losing_trades': len([t for t in self.trading_engine.trade_history if t.pnl < 0]) if self.trading_engine else 0,
                'max_positions': len(self.trading_engine.open_trades) if self.trading_engine else 0,
                'trading_halted': self.risk_manager.trading_halted if self.risk_manager else False,
                'halt_reason': self.risk_manager.halt_reason if self.risk_manager else ''
            }
        
        self.state_manager.start_auto_save(get_state)
    
    def start(self) -> bool:
        """
        Start the trading bot
        
        Returns:
            True if started successfully
        """
        if self.is_running:
            self.logger.warning("Bot is already running")
            return True
        
        self.logger.info("Starting Algo Trading Bot...")
        
        # Initialize if not done
        if not self.broker:
            if not self.initialize():
                return False
        
        self.is_running = True
        self.notifier.notify_startup()
        
        # Start web dashboard server
        if WEB_DASHBOARD_AVAILABLE:
            dashboard_url = start_dashboard_server(5000)
            self.logger.info(f"Web Dashboard: {dashboard_url}")
        
        # Display initial dashboard
        self._display_dashboard()
        
        # Main trading loop
        self._run_trading_loop()
        
        return True
    
    def stop(self):
        """Stop the trading bot"""
        if not self.is_running:
            return
            
        self.logger.info("Stopping Algo Trading Bot...")
        
        # Stop auto-save
        if self.state_manager:
            self.state_manager.stop_auto_save()
        
        # Square off all positions
        self._square_off_all()
        
        # Save reports
        self._save_daily_reports()
        
        self.is_running = False
        self.notifier.notify_shutdown()
        
        # Disconnect broker
        if self.broker:
            self.broker.disconnect()
        
        # Close database
        if self.db:
            self.db.close()
    
    def _run_trading_loop(self):
        """Main trading loop"""
        while self.is_running:
            try:
                # SEBI 2026: Check kill switch at start of each loop
                if self._check_kill_switch():
                    self.logger.critical("Kill switch triggered - stopping bot")
                    self._trigger_kill_switch("kill_switch_check")
                    break
                
                # Check market hours
                is_open, status = self.signal_generator.check_market_hours()
                
                if is_open and not self.is_market_open:
                    # Market just opened
                    self.logger.info("Market opened - starting trading")
                    self.is_market_open = True
                    self._on_market_open()
                    
                elif not is_open and self.is_market_open:
                    # Market just closed
                    self.logger.info("Market closed - squaring off")
                    self.is_market_open = False
                    self._on_market_close()
                
                if self.is_market_open:
                    # Execute trading logic
                    self._execute_trading()
                    # Display live dashboard
                    self._display_dashboard()
                
                # Sleep before next iteration
                time.sleep(self.scheduler_config.CHECK_INTERVAL_SECONDS)
                
            except Exception as e:
                self.logger.error(f"Error in trading loop: {e}")
                self.notifier.notify_error(str(e))
                time.sleep(60)  # Wait longer on error
    
    def _on_market_open(self):
        """Handle market open with pre-market analysis"""
        # Reset daily counters
        self.risk_manager.reset_daily()
        self.portfolio_tracker.reset_session()
        
        # Log start of day
        self.logger.info(f"New trading day - Capital: ₹{self.risk_config.INITIAL_CAPITAL}")
        
        # Run pre-market analysis
        self._run_pre_market_scan()
    
    def _on_market_close(self):
        """Handle market close - square off positions"""
        # Log end of day
        self.logger.info("Market closing - squaring off all positions")
        
        # Square off all positions
        self._square_off_all()
        
        # Save daily reports
        self._save_daily_reports()
        
        # Display final dashboard
        self._display_dashboard()
    
    def _display_dashboard(self):
        """Display live trading dashboard in console"""
        try:
            # Clear screen (cross-platform)
            os.system('cls' if os.name == 'nt' else 'clear')
            
            # Header
            print("\n" + "="*60)
            print("         ALGO TRADING BOT - LIVE DASHBOARD")
            print("="*60)
            
            # Time
            now = datetime.now()
            print(f"  Time: {now.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  Mode: {self.trading_mode.upper()}")
            print("-"*60)
            
            # Capital & P&L
            capital = self.risk_manager.current_capital if self.risk_manager else 0
            daily_pnl = self.trading_engine.daily_pnl if self.trading_engine else 0
            pnl_percent = (daily_pnl / capital * 100) if capital > 0 else 0
            
            print(f"  CAPITAL INFO:")
            print(f"    Current Capital: Rs.{capital:,.2f}")
            print(f"    Daily P&L:       Rs.{daily_pnl:,.2f} ({pnl_percent:+.2f}%)")
            print("-"*60)
            
            # Positions
            open_trades = self.trading_engine.open_trades if self.trading_engine else {}
            print(f"  POSITIONS ({len(open_trades)} open):")
            
            if open_trades:
                print(f"    {'Symbol':<12} {'Qty':>5} {'Entry':>10} {'Current':>10} {'P&L':>12}")
                print(f"    {'-'*12} {'-'*5} {'-'*10} {'-'*10} {'-'*12}")
                
                total_pnl = 0
                for symbol, trade in open_trades.items():
                    # Get current price
                    current_price = trade.exit_price if trade.exit_price else trade.entry_price
                    pnl = (current_price - trade.entry_price) * trade.quantity
                    total_pnl += pnl
                    
                    print(f"    {symbol:<12} {trade.quantity:>5} Rs.{trade.entry_price:>8.2f} Rs.{current_price:>8.2f} Rs.{pnl:>10.2f}")
                
                print(f"    {'Total P&L':>42} Rs.{total_pnl:>10.2f}")
            else:
                print("    No open positions")
            
            print("-"*60)
            
            # Trade History
            trade_history = self.trading_engine.trade_history if self.trading_engine else []
            print(f"  TODAY'S TRADES: {len(trade_history)}")
            
            if trade_history:
                # Show last 5 trades
                recent = trade_history[-5:]
                for trade in recent:
                    status = "CLOSED" if trade.status == "CLOSED" else "OPEN"
                    print(f"    {trade.signal.value:4} {trade.quantity:4} {trade.symbol:<10} @ Rs.{trade.entry_price:>8.2f} | P&L: Rs.{trade.pnl:>8.2f} [{status}]")
            
            print("-"*60)
            
            # Market Status
            is_open, status = self.signal_generator.check_market_hours()
            print(f"  MARKET STATUS: {status}")
            
            # Kill Switch
            kill_triggered = self._check_kill_switch()
            if kill_triggered:
                print("  [!] KILL SWITCH TRIGGERED - STOPPING BOT [!]")
            
            print("="*60 + "\n")
            
        except Exception as e:
            self.logger.error(f"Dashboard display error: {e}")
        
        # Update web dashboard with current data
        if WEB_DASHBOARD_AVAILABLE and web_dashboard_data is not None:
            try:
                open_trades = self.trading_engine.open_trades if self.trading_engine else {}
                trade_history = self.trading_engine.trade_history if self.trading_engine else []
                is_open, market_status = self.signal_generator.check_market_hours()
                
                # Convert trade objects to dict for JSON
                positions = []
                for symbol, trade in open_trades.items():
                    positions.append({
                        "symbol": symbol,
                        "quantity": trade.quantity,
                        "entry_price": trade.entry_price,
                        "current_price": trade.exit_price if trade.exit_price else trade.entry_price
                    })
                
                trades = []
                for trade in trade_history:
                    trades.append({
                        "signal": trade.signal.value,
                        "quantity": trade.quantity,
                        "symbol": trade.symbol,
                        "entry_price": trade.entry_price,
                        "pnl": trade.pnl
                    })
                
                # Update web dashboard data
                web_dashboard_data["is_running"] = self.is_running
                web_dashboard_data["mode"] = self.trading_mode
                web_dashboard_data["capital"] = self.risk_manager.current_capital if self.risk_manager else 0
                web_dashboard_data["daily_pnl"] = self.trading_engine.daily_pnl if self.trading_engine else 0
                web_dashboard_data["positions"] = positions
                web_dashboard_data["trades"] = trades
                web_dashboard_data["market_status"] = market_status
                web_dashboard_data["last_update"] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            except Exception as e:
                self.logger.error(f"Web dashboard update error: {e}")
        
        # Schedule overnight ML model retraining
        self.logger.info("Scheduling overnight model retraining...")
        self._run_overnight_retrain()
    
    def _run_overnight_retrain(self):
        """
        Run overnight ML model retraining with updated data
        This is called after market close for continuous learning
        """
        try:
            self.logger.info("Starting overnight ML model retraining...")
            
            # Collect historical data from the day
            # In production, fetch from database/API
            historical_data = self._collect_trading_data()
            
            # Retrain ML models
            success = self.hybrid_signal_generator.retrain_models(historical_data)
            
            if success:
                self.logger.info("ML models retrained successfully")
                # Save models
                self.hybrid_signal_generator.ml_predictor.save_models(
                    str(self.reporting_config.REPORTS_DIR)
                )
            else:
                self.logger.warning("ML model retraining failed")
                
        except Exception as e:
            self.logger.error(f"Overnight retraining error: {e}")
    
    def _collect_trading_data(self) -> Dict[str, List]:
        """Collect historical trading data for ML training"""
        # In production, this would fetch from database
        # Return structure for ML training
        data = {}
        
        for symbol in self.stocks:
            # Fetch historical data
            # In real implementation, fetch from API
            data[symbol] = []
        
        return data
    
    def _execute_trading(self):
        """Execute trading logic using hybrid approach"""
        # Check if should trade
        can_trade, reason = self.risk_manager.can_open_position()
        if not can_trade:
            self.logger.debug(f"Cannot trade: {reason}")
            
            # Check if need to exit positions due to stop loss
            self._check_exit_conditions()
            return
        
        # Check exit conditions for open positions
        self._check_exit_conditions()
        
        # Check if max positions reached
        if len(self.trading_engine.open_trades) >= self.risk_config.MAX_POSITIONS:
            return
        
        # Generate hybrid signals (Rule + ML)
        best_signal = self._get_best_hybrid_signal()
        
        if best_signal and best_signal["confidence"] >= 60:
            # Execute trade
            self._execute_hybrid_trade(best_signal)
    
    def _get_best_hybrid_signal(self) -> Optional[Dict]:
        """Get best trading signal from hybrid generator"""
        # Use pre-generated daily signals
        for signal in self.daily_signals:
            if signal["signal"] in ["BUY", "SELL"] and signal["confidence"] >= 60:
                return signal
        
        # If no good pre-market signal, scan live
        return self.hybrid_signal_generator.get_best_signal(
            self.stocks, "NSE", "momentum"
        )
    
    def _execute_hybrid_trade(self, signal: Dict):
        """Execute a trade using hybrid signal (Rule + ML aligned)"""
        symbol = signal["symbol"]
        exchange = signal["exchange"]
        action = signal["signal"]
        
        # Get quote
        quote = self.broker.get_quote(symbol, exchange)
        if not quote:
            return
        
        # Calculate position size
        quantity = self.position_sizer.calculate_optimal(
            quote.last_price,
            self.risk_config.STOP_LOSS_PERCENT
        )
        
        # Validate trade
        valid, reason = self.risk_manager.validate_trade(
            symbol, exchange, quantity, quote.last_price
        )
        
        if not valid:
            self.logger.debug(f"Trade validation failed: {reason}")
            return
        
        # Execute trade
        from trading.engine import TradeSignal
        trade_signal = TradeSignal.BUY if action == "BUY" else TradeSignal.SELL
        
        trade = self.trading_engine.execute_trade(
            symbol, exchange, trade_signal, quantity
        )
        
        if trade:
            # Notify with hybrid signal info
            self.notifier.notify_trade(
                symbol, action, quantity, quote.last_price
            )
            self.logger.info(f"HYBRID TRADE: {action} {quantity} {symbol} @ ₹{quote.last_price:.2f}")
            self.logger.info(f"  Rule: {signal.get('rule_signal')}, ML: {signal.get('ml_signal')}, Conf: {signal.get('confidence')}%")
    
    def _execute_signal(self, signal: Dict):
        """Execute a trading signal"""
        symbol = signal["symbol"]
        exchange = signal["exchange"]
        action = signal["signal"]
        
        # Get quote
        quote = self.broker.get_quote(symbol, exchange)
        if not quote:
            return
        
        # Calculate position size
        quantity = self.position_sizer.calculate_optimal(
            quote.last_price,
            self.risk_config.STOP_LOSS_PERCENT
        )
        
        # Validate trade
        valid, reason = self.risk_manager.validate_trade(
            symbol, exchange, quantity, quote.last_price
        )
        
        if not valid:
            self.logger.debug(f"Trade validation failed: {reason}")
            return
        
        # Execute trade
        from .trading.engine import TradeSignal
        trade_signal = TradeSignal.BUY if action == "BUY" else TradeSignal.SELL
        
        trade = self.trading_engine.execute_trade(
            symbol, exchange, trade_signal, quantity
        )
        
        if trade:
            self.notifier.notify_trade(
                symbol, action, quantity, quote.last_price
            )
    
    def _check_exit_conditions(self):
        """Check exit conditions for open positions"""
        to_close = self.trading_engine.check_exit_conditions()
        
        for symbol in to_close:
            self.trading_engine.close_trade(symbol)
    
    def _square_off_all(self):
        """Square off all open positions"""
        results = self.trading_engine.square_off_all()
        
        positions_closed = sum(1 for v in results.values() if v)
        self.notifier.notify_market_close(positions_closed)
        
    def _run_pre_market_scan(self):
        """Run comprehensive pre-market analysis"""
        self.logger.info("Running pre-market analysis...")
        
        # Step 1: Connect and get account info
        self.logger.info("Step 1: Fetching account information...")
        portfolio = self.broker.get_portfolio()
        margin = self.broker.get_margin()
        self.logger.info(f"Available Margin: ₹{margin.get('available', 0):.2f}")
        
        # Step 2: Load historical data for all symbols
        self.logger.info("Step 2: Loading historical data...")
        self._load_historical_data()
        
        # Step 3: Calculate technical indicators
        self.logger.info("Step 3: Calculating technical indicators...")
        self._calculate_indicators()
        
        # Step 4: Generate ML predictions
        self.logger.info("Step 4: Running ML predictions...")
        self._run_ml_predictions()
        
        # Step 5: Generate hybrid signals
        self.logger.info("Step 5: Generating hybrid signals...")
        self.daily_signals = self._generate_hybrid_signals()
        
        self.logger.info(f"Pre-market analysis complete - {len(self.daily_signals)} signals generated")
    
    def _load_historical_data(self):
        """Load historical data for all trading symbols"""
        # In production, fetch from broker API
        # For now, prepare placeholder data structure
        for symbol in self.stocks + self.derivatives:
            # This would fetch from API in real implementation
            self.historical_data[symbol] = []
    
    def _calculate_indicators(self):
        """Calculate technical indicators"""
        # This would calculate RSI, MACD, Bollinger Bands, etc.
        # Already handled in strategy and ML modules
        pass
    
    def _run_ml_predictions(self):
        """Run ML predictions for all symbols"""
        self.ml_predictions = {}
        
        for symbol in self.stocks:
            try:
                # Generate ML prediction
                prediction = self.hybrid_signal_generator.ml_predictor.predict(
                    symbol, 
                    self.historical_data.get(symbol, [])
                )
                self.ml_predictions[symbol] = prediction
            except Exception as e:
                self.logger.error(f"ML prediction failed for {symbol}: {e}")
    
    def _generate_hybrid_signals(self) -> List[Dict]:
        """Generate hybrid signals using rule-based + ML"""
        signals = []
        
        # Use hybrid signal generator
        signals = self.hybrid_signal_generator.scan_symbols_hybrid(self.stocks, "NSE")
        
        # Also scan derivatives
        derivative_signals = self.hybrid_signal_generator.scan_symbols_hybrid(
            self.derivatives, "NFO"
        )
        signals.extend(derivative_signals)
        
        return signals
    
    def _save_daily_reports(self):
        """Save daily reports"""
        # Save trade history
        trade_file = self.reporting_config.REPORTS_DIR / f"trades_{datetime.now().strftime('%Y%m%d')}.csv"
        self.portfolio_tracker.save_to_csv(trade_file)
        
        # Save JSON
        json_file = self.reporting_config.REPORTS_DIR / f"trades_{datetime.now().strftime('%Y%m%d')}.json"
        self.portfolio_tracker.save_to_json(json_file)
        
        # Save HTML report
        html_file = self.reporting_config.REPORTS_DIR / f"report_{datetime.now().strftime('%Y%m%d')}.html"
        self.report_generator.save_html_report(html_file)
    
    def get_status(self) -> Dict:
        """Get current bot status"""
        return {
            "is_running": self.is_running,
            "is_market_open": self.is_market_open,
            "capital": self.risk_manager.current_capital if self.risk_manager else 0,
            "daily_pnl": self.portfolio_tracker.get_session_pnl() if self.portfolio_tracker else 0,
            "open_positions": len(self.trading_engine.open_trades) if self.trading_engine else 0,
            "current_time": datetime.now().isoformat()
        }
    
    def force_square_off(self):
        """Manually force square off all positions"""
        self.logger.warning("Force square off initiated")
        self._square_off_all()
    
    def get_portfolio_summary(self) -> str:
        """Get portfolio summary"""
        if not self.report_generator:
            return "Bot not initialized"
            
        return self.report_generator.generate_comprehensive_report(
            self.risk_manager.get_risk_metrics() if self.risk_manager else None
        )
