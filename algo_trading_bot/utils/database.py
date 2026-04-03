"""
Database Module
===============
SQLite persistence for Algo Trading Bot
Implements state persistence, order history, and trade tracking
"""

import sqlite3
import json
import logging
import threading
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, date
from pathlib import Path
from dataclasses import dataclass, asdict

try:
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import DATA_DIR
except ImportError:
    DATA_DIR = Path(__file__).parent.parent / "data"


@dataclass
class OrderRecord:
    """Order record for database"""
    order_id: str
    symbol: str
    exchange: str
    transaction_type: str
    quantity: int
    price: float
    order_type: str
    product_type: str
    status: str
    average_price: float
    strategy_id: str
    timestamp: str
    updated_at: str


@dataclass
class PositionRecord:
    """Position record for database"""
    symbol: str
    exchange: str
    quantity: int
    average_price: float
    current_price: float
    pnl: float
    pnl_percent: float
    product_type: str
    signal: str
    entry_time: str
    stop_loss: float
    target: float
    is_active: bool


@dataclass
class DailySummary:
    """Daily summary record"""
    date: str
    initial_capital: float
    current_capital: float
    daily_pnl: float
    total_pnl: float
    trades_count: int
    winning_trades: int
    losing_trades: int
    max_positions: int
    trading_halted: bool
    halt_reason: str


class Database:
    """
    SQLite Database for persistent state management
    Saves state every 60 seconds, supports restart recovery
    """
    
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls, db_path: Path = None):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self, db_path: Path = None):
        if hasattr(self, '_initialized') and self._initialized:
            return
            
        if db_path is None:
            db_path = DATA_DIR / "trading_bot.db"
        
        self.db_path = db_path
        self.logger = logging.getLogger("Database")
        self._connection: Optional[sqlite3.Connection] = None
        self._last_save_time = time.time()
        self._save_interval = 60  # Save every 60 seconds
        self._dirty = False
        
        self._initialize()
        self._initialized = True
    
    def _initialize(self):
        """Initialize database and create tables"""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        self._connection = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        
        self._create_tables()
        self.logger.info(f"Database initialized at {self.db_path}")
    
    def _create_tables(self):
        """Create all required tables"""
        cursor = self._connection.cursor()
        
        # Orders table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT UNIQUE NOT NULL,
                symbol TEXT NOT NULL,
                exchange TEXT NOT NULL,
                transaction_type TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                price REAL NOT NULL,
                order_type TEXT NOT NULL,
                product_type TEXT NOT NULL,
                status TEXT NOT NULL,
                average_price REAL DEFAULT 0,
                strategy_id TEXT,
                timestamp TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # Positions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS positions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                exchange TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                average_price REAL NOT NULL,
                current_price REAL DEFAULT 0,
                pnl REAL DEFAULT 0,
                pnl_percent REAL DEFAULT 0,
                product_type TEXT NOT NULL,
                signal TEXT NOT NULL,
                entry_time TEXT NOT NULL,
                stop_loss REAL DEFAULT 0,
                target REAL DEFAULT 0,
                is_active INTEGER DEFAULT 1,
                UNIQUE(symbol, exchange)
            )
        """)
        
        # Daily summary table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS daily_summary (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT UNIQUE NOT NULL,
                initial_capital REAL NOT NULL,
                current_capital REAL NOT NULL,
                daily_pnl REAL DEFAULT 0,
                total_pnl REAL DEFAULT 0,
                trades_count INTEGER DEFAULT 0,
                winning_trades INTEGER DEFAULT 0,
                losing_trades INTEGER DEFAULT 0,
                max_positions INTEGER DEFAULT 0,
                trading_halted INTEGER DEFAULT 0,
                halt_reason TEXT
            )
        """)
        
        # Bot state table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS bot_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        
        # Trade history table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trade_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT,
                symbol TEXT NOT NULL,
                exchange TEXT NOT NULL,
                signal TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                entry_price REAL NOT NULL,
                exit_price REAL,
                entry_time TEXT NOT NULL,
                exit_time TEXT,
                pnl REAL DEFAULT 0,
                pnl_percent REAL DEFAULT 0,
                exit_reason TEXT,
                strategy_id TEXT
            )
        """)
        
        # Order stats table for throttling
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS order_stats (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                order_count INTEGER DEFAULT 1
            )
        """)
        
        # Kill switch status table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS kill_switch (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                triggered INTEGER DEFAULT 0,
                triggered_at TEXT,
                reason TEXT,
                triggered_by TEXT
            )
        """)
        
        # Insert initial kill switch state if not exists
        cursor.execute("""
            INSERT OR IGNORE INTO kill_switch (id, triggered) VALUES (1, 0)
        """)
        
        self._connection.commit()
    
    def save_order(self, order: OrderRecord):
        """Save or update an order"""
        cursor = self._connection.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO orders 
            (order_id, symbol, exchange, transaction_type, quantity, price, 
             order_type, product_type, status, average_price, strategy_id, 
             timestamp, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            order.order_id, order.symbol, order.exchange, order.transaction_type,
            order.quantity, order.price, order.order_type, order.product_type,
            order.status, order.average_price, order.strategy_id,
            order.timestamp, order.updated_at
        ))
        self._connection.commit()
        self._dirty = True
    
    def get_active_orders(self) -> List[Dict]:
        """Get all pending orders"""
        cursor = self._connection.cursor()
        cursor.execute("""
            SELECT * FROM orders WHERE status IN ('PENDING', 'OPEN', 'TRIGGER_PENDING')
        """)
        return [dict(row) for row in cursor.fetchall()]
    
    def get_order_by_id(self, order_id: str) -> Optional[Dict]:
        """Get order by ID"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def update_order_status(self, order_id: str, status: str, average_price: float = 0):
        """Update order status"""
        cursor = self._connection.cursor()
        cursor.execute("""
            UPDATE orders SET status = ?, average_price = ?, updated_at = ?
            WHERE order_id = ?
        """, (status, average_price, datetime.now().isoformat(), order_id))
        self._connection.commit()
        self._dirty = True
    
    def save_position(self, position: PositionRecord):
        """Save or update a position"""
        cursor = self._connection.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO positions
            (symbol, exchange, quantity, average_price, current_price, pnl,
             pnl_percent, product_type, signal, entry_time, stop_loss, target, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            position.symbol, position.exchange, position.quantity,
            position.average_price, position.current_price, position.pnl,
            position.pnl_percent, position.product_type, position.signal,
            position.entry_time, position.stop_loss, position.target,
            1 if position.is_active else 0
        ))
        self._connection.commit()
        self._dirty = True
    
    def get_active_positions(self) -> List[Dict]:
        """Get all active positions"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM positions WHERE is_active = 1")
        return [dict(row) for row in cursor.fetchall()]
    
    def close_position(self, symbol: str, exit_price: float, exit_reason: str):
        """Close a position and move to history"""
        cursor = self._connection.cursor()
        
        # Get position
        cursor.execute("""
            SELECT * FROM positions WHERE symbol = ? AND is_active = 1
        """, (symbol,))
        pos = cursor.fetchone()
        
        if not pos:
            return None
        
        pos = dict(pos)
        
        # Calculate P&L
        pnl = (exit_price - pos['average_price']) * pos['quantity']
        pnl_percent = (pnl / (pos['average_price'] * pos['quantity'])) * 100 if pos['average_price'] > 0 else 0
        
        # Move to history
        cursor.execute("""
            INSERT INTO trade_history
            (symbol, exchange, signal, quantity, entry_price, exit_price,
             entry_time, exit_time, pnl, pnl_percent, exit_reason, strategy_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            pos['symbol'], pos['exchange'], pos['signal'], pos['quantity'],
            pos['average_price'], exit_price, pos['entry_time'],
            datetime.now().isoformat(), pnl, pnl_percent, exit_reason, None
        ))
        
        # Deactivate position
        cursor.execute("UPDATE positions SET is_active = 0 WHERE symbol = ?", (symbol,))
        self._connection.commit()
        self._dirty = True
        
        return {"pnl": pnl, "pnl_percent": pnl_percent}
    
    def get_daily_summary(self, date_str: str = None) -> Optional[Dict]:
        """Get daily summary"""
        if date_str is None:
            date_str = date.today().isoformat()
        
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM daily_summary WHERE date = ?", (date_str,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def save_daily_summary(self, summary: DailySummary):
        """Save daily summary"""
        cursor = self._connection.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO daily_summary
            (date, initial_capital, current_capital, daily_pnl, total_pnl,
             trades_count, winning_trades, losing_trades, max_positions,
             trading_halted, halt_reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            summary.date, summary.initial_capital, summary.current_capital,
            summary.daily_pnl, summary.total_pnl, summary.trades_count,
            summary.winning_trades, summary.losing_trades, summary.max_positions,
            1 if summary.trading_halted else 0, summary.halt_reason
        ))
        self._connection.commit()
    
    def save_bot_state(self, key: str, value: Any):
        """Save bot state"""
        cursor = self._connection.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO bot_state (key, value, updated_at)
            VALUES (?, ?, ?)
        """, (key, json.dumps(value), datetime.now().isoformat()))
        self._connection.commit()
        self._dirty = True
    
    def get_bot_state(self, key: str, default: Any = None) -> Any:
        """Get bot state"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT value FROM bot_state WHERE key = ?", (key,))
        row = cursor.fetchone()
        return json.loads(row['value']) if row else default
    
    def get_last_session_state(self) -> Optional[Dict]:
        """Get last session state for recovery"""
        cursor = self._connection.cursor()
        
        # Get last day's summary
        cursor.execute("""
            SELECT * FROM daily_summary 
            ORDER BY date DESC LIMIT 1
        """)
        summary = dict(cursor.fetchone()) if cursor.fetchone() else None
        
        # Get active positions
        positions = self.get_active_positions()
        
        # Get today's date
        today = date.today().isoformat()
        
        return {
            "summary": summary,
            "active_positions": positions,
            "recovery_date": today,
            "has_active_trades": len(positions) > 0
        }
    
    def record_order_for_throttle(self):
        """Record an order for throttling statistics"""
        cursor = self._connection.cursor()
        cursor.execute("""
            INSERT INTO order_stats (timestamp, order_count)
            VALUES (?, 1)
        """, (datetime.now().isoformat(),))
        self._connection.commit()
    
    def get_orders_last_second(self) -> int:
        """Get number of orders in the last second"""
        cursor = self._connection.cursor()
        one_second_ago = (datetime.now()).timestamp() - 1
        cursor.execute("""
            SELECT COUNT(*) as count FROM order_stats 
            WHERE datetime(timestamp) > datetime('now', '-1 second')
        """)
        return cursor.fetchone()['count']
    
    def get_orders_last_minute(self) -> int:
        """Get number of orders in the last minute"""
        cursor = self._connection.cursor()
        cursor.execute("""
            SELECT SUM(order_count) as count FROM order_stats 
            WHERE datetime(timestamp) > datetime('now', '-1 minute')
        """)
        result = cursor.fetchone()
        return result['count'] if result and result['count'] else 0
    
    def check_kill_switch(self) -> bool:
        """Check if kill switch is triggered"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT triggered FROM kill_switch WHERE id = 1")
        row = cursor.fetchone()
        return row['triggered'] == 1 if row else False
    
    def get_kill_switch_info(self) -> Optional[Dict]:
        """Get kill switch info"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM kill_switch WHERE id = 1")
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def trigger_kill_switch(self, reason: str, triggered_by: str = "system"):
        """Trigger kill switch"""
        cursor = self._connection.cursor()
        cursor.execute("""
            UPDATE kill_switch SET 
                triggered = 1,
                triggered_at = ?,
                reason = ?,
                triggered_by = ?
            WHERE id = 1
        """, (datetime.now().isoformat(), reason, triggered_by))
        self._connection.commit()
        self.logger.critical(f"KILL SWITCH TRIGGERED: {reason} by {triggered_by}")
    
    def reset_kill_switch(self):
        """Reset kill switch"""
        cursor = self._connection.cursor()
        cursor.execute("""
            UPDATE kill_switch SET 
                triggered = 0,
                triggered_at = NULL,
                reason = NULL,
                triggered_by = NULL
            WHERE id = 1
        """)
        self._connection.commit()
    
    def should_save(self) -> bool:
        """Check if should save based on interval"""
        now = time.time()
        if now - self._last_save_time >= self._save_interval:
            self._last_save_time = now
            return True
        return self._dirty
    
    def force_save(self):
        """Force save dirty state"""
        self._dirty = False
        self._last_save_time = time.time()
    
    def close(self):
        """Close database connection"""
        if self._connection:
            self._connection.close()
            self.logger.info("Database connection closed")


class StateManager:
    """
    Manages bot state persistence with auto-save every 60 seconds
    """
    
    def __init__(self, db: Database = None):
        self.db = db or Database()
        self.logger = logging.getLogger("StateManager")
        self._save_thread = None
        self._running = False
    
    def start_auto_save(self, bot_state_getter):
        """
        Start auto-save thread
        
        Args:
            bot_state_getter: Callable that returns current bot state dict
        """
        self._running = True
        
        def save_loop():
            while self._running:
                time.sleep(60)  # Save every 60 seconds
                
                if not self._running:
                    break
                
                try:
                    state = bot_state_getter()
                    self._save_state(state)
                    self.logger.debug("State auto-saved")
                except Exception as e:
                    self.logger.error(f"Auto-save failed: {e}")
        
        self._save_thread = threading.Thread(target=save_loop, daemon=True)
        self._save_thread.start()
        self.logger.info("Auto-save started")
    
    def stop_auto_save(self):
        """Stop auto-save thread"""
        self._running = False
        if self._save_thread:
            self._save_thread.join(timeout=5)
    
    def _save_state(self, state: Dict):
        """Save bot state"""
        # Save positions
        for pos in state.get('positions', []):
            self.db.save_position(PositionRecord(
                symbol=pos.get('symbol', ''),
                exchange=pos.get('exchange', 'NSE'),
                quantity=pos.get('quantity', 0),
                average_price=pos.get('average_price', 0),
                current_price=pos.get('current_price', 0),
                pnl=pos.get('pnl', 0),
                pnl_percent=pos.get('pnl_percent', 0),
                product_type=pos.get('product_type', 'MIS'),
                signal=pos.get('signal', 'BUY'),
                entry_time=pos.get('entry_time', datetime.now().isoformat()),
                stop_loss=pos.get('stop_loss', 0),
                target=pos.get('target', 0),
                is_active=pos.get('is_active', True)
            ))
        
        # Save bot state
        self.db.save_bot_state('current_capital', state.get('current_capital', 0))
        self.db.save_bot_state('daily_pnl', state.get('daily_pnl', 0))
        self.db.save_bot_state('daily_trades', state.get('daily_trades', 0))
        self.db.save_bot_state('trading_halted', state.get('trading_halted', False))
        self.db.save_bot_state('last_update', datetime.now().isoformat())
        
        # Save daily summary
        summary = DailySummary(
            date=date.today().isoformat(),
            initial_capital=state.get('initial_capital', 0),
            current_capital=state.get('current_capital', 0),
            daily_pnl=state.get('daily_pnl', 0),
            total_pnl=state.get('total_pnl', 0),
            trades_count=state.get('daily_trades', 0),
            winning_trades=state.get('winning_trades', 0),
            losing_trades=state.get('losing_trades', 0),
            max_positions=state.get('max_positions', 0),
            trading_halted=state.get('trading_halted', False),
            halt_reason=state.get('halt_reason', '')
        )
        self.db.save_daily_summary(summary)
    
    def load_state(self) -> Dict:
        """Load bot state from database"""
        state = {
            'positions': [],
            'current_capital': 0,
            'daily_pnl': 0,
            'daily_trades': 0,
            'trading_halted': False,
            'halt_reason': ''
        }
        
        # Load active positions
        state['positions'] = self.db.get_active_positions()
        
        # Load bot state
        state['current_capital'] = self.db.get_bot_state('current_capital', 0)
        state['daily_pnl'] = self.db.get_bot_state('daily_pnl', 0)
        state['daily_trades'] = self.db.get_bot_state('daily_trades', 0)
        state['trading_halted'] = self.db.get_bot_state('trading_halted', False)
        
        # Check for recovery
        last_session = self.db.get_last_session_state()
        if last_session and last_session.get('has_active_trades'):
            self.logger.warning(f"Found {len(state['positions'])} active positions to recover")
        
        return state


# Singleton instance
_db_instance: Optional[Database] = None


def get_database(db_path: Path = None) -> Database:
    """Get database singleton instance"""
    global _db_instance
    if _db_instance is None:
        _db_instance = Database(db_path)
    return _db_instance


class DatabaseManager:
    """
    SQLite Database Manager for trade tracking
    Handles trades table for daily P&L tracking across restarts
    """
    
    def __init__(self, db_path: str = None):
        if db_path is None:
            base_dir = Path(__file__).parent.parent
            db_path = str(base_dir / "data" / "trading_bot.db")
        
        self.db_path = db_path
        self.logger = logging.getLogger("DatabaseManager")
        
        # Ensure directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Create connection
        self._connection = sqlite3.connect(db_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        
        # Initialize trades table
        self._create_trades_table()
        
        self.logger.info(f"DatabaseManager initialized at {db_path}")
    
    def _create_trades_table(self):
        """Create trades table on first run"""
        cursor = self._connection.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                symbol TEXT NOT NULL,
                buy_price REAL NOT NULL,
                sell_price REAL,
                quantity INTEGER NOT NULL,
                pnl REAL DEFAULT 0,
                status TEXT NOT NULL
            )
        """)
        
        self._connection.commit()
        self.logger.info("Trades table created/verified")
    
    def add_trade(self, symbol: str, buy_price: float, quantity: int, 
                  status: str = "OPEN") -> int:
        """
        Add a new trade (buy entry)
        
        Args:
            symbol: Trading symbol
            buy_price: Buy price
            quantity: Number of shares
            status: Trade status (OPEN, CLOSED)
            
        Returns:
            Trade ID
        """
        cursor = self._connection.cursor()
        
        cursor.execute("""
            INSERT INTO trades (timestamp, symbol, buy_price, sell_price, quantity, pnl, status)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            datetime.now().isoformat(),
            symbol,
            buy_price,
            None,  # sell_price (not set yet)
            quantity,
            0,    # pnl (not calculated yet)
            status
        ))
        
        self._connection.commit()
        return cursor.lastrowid
    
    def close_trade(self, trade_id: int, sell_price: float) -> Optional[Dict]:
        """
        Close a trade (sell exit) and calculate P&L
        
        Args:
            trade_id: Trade ID to close
            sell_price: Sell price
            
        Returns:
            Trade details with P&L
        """
        cursor = self._connection.cursor()
        
        # Get trade
        cursor.execute("SELECT * FROM trades WHERE id = ?", (trade_id,))
        trade = cursor.fetchone()
        
        if not trade:
            self.logger.error(f"Trade {trade_id} not found")
            return None
        
        trade = dict(trade)
        
        # Calculate P&L
        buy_price = trade['buy_price']
        quantity = trade['quantity']
        pnl = (sell_price - buy_price) * quantity
        
        # Update trade
        cursor.execute("""
            UPDATE trades 
            SET sell_price = ?, pnl = ?, status = ?, timestamp = ?
            WHERE id = ?
        """, (sell_price, pnl, "CLOSED", datetime.now().isoformat(), trade_id))
        
        self._connection.commit()
        
        return {
            "id": trade_id,
            "symbol": trade['symbol'],
            "buy_price": buy_price,
            "sell_price": sell_price,
            "quantity": quantity,
            "pnl": pnl,
            "status": "CLOSED"
        }
    
    def get_open_trades(self) -> List[Dict]:
        """Get all open trades"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM trades WHERE status = 'OPEN'")
        return [dict(row) for row in cursor.fetchall()]
    
    def get_trade_by_id(self, trade_id: int) -> Optional[Dict]:
        """Get a specific trade by ID"""
        cursor = self._connection.cursor()
        cursor.execute("SELECT * FROM trades WHERE id = ?", (trade_id,))
        row = cursor.fetchone()
        return dict(row) if row else None
    
    def get_daily_pnl(self, date_str: str = None) -> float:
        """
        Get total P&L for a specific date
        Used by RiskManager for loss/profit limit enforcement
        
        Args:
            date_str: Date string (YYYY-MM-DD). If None, uses today.
            
        Returns:
            Total P&L for the day
        """
        if date_str is None:
            date_str = date.today().isoformat()
        
        cursor = self._connection.cursor()
        
        # Get all closed trades for the date
        cursor.execute("""
            SELECT SUM(pnl) as total_pnl 
            FROM trades 
            WHERE status = 'CLOSED' 
            AND timestamp LIKE ?
        """, (f"{date_str}%",))
        
        row = cursor.fetchone()
        return row['total_pnl'] if row and row['total_pnl'] else 0.0
    
    def get_all_trades_for_date(self, date_str: str = None) -> List[Dict]:
        """Get all trades for a specific date"""
        if date_str is None:
            date_str = date.today().isoformat()
        
        cursor = self._connection.cursor()
        cursor.execute("""
            SELECT * FROM trades 
            WHERE timestamp LIKE ?
            ORDER BY timestamp DESC
        """, (f"{date_str}%",))
        
        return [dict(row) for row in cursor.fetchall()]
    
    def get_total_closed_pnl(self) -> float:
        """Get total P&L from all closed trades"""
        cursor = self._connection.cursor()
        cursor.execute("""
            SELECT SUM(pnl) as total_pnl 
            FROM trades 
            WHERE status = 'CLOSED'
        """)
        row = cursor.fetchone()
        return row['total_pnl'] if row and row['total_pnl'] else 0.0
    
    def update_trade_status(self, trade_id: int, status: str):
        """Update trade status"""
        cursor = self._connection.cursor()
        cursor.execute("""
            UPDATE trades SET status = ?, timestamp = ? WHERE id = ?
        """, (status, datetime.now().isoformat(), trade_id))
        self._connection.commit()
    
    def close(self):
        """Close database connection"""
        if self._connection:
            self._connection.close()
            self.logger.info("DatabaseManager connection closed")


# Singleton for DatabaseManager
_db_manager_instance: Optional[DatabaseManager] = None


def get_db_manager(db_path: str = None) -> DatabaseManager:
    """Get DatabaseManager singleton instance"""
    global _db_manager_instance
    if _db_manager_instance is None:
        _db_manager_instance = DatabaseManager(db_path)
    return _db_manager_instance