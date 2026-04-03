"""
Risk Manager
=============
Enforces all risk management rules
"""

import logging
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
import sys
from pathlib import Path

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import RiskConfig, TradingConfig
    from brokers.base import BaseBroker, Position
    from utils.database import DatabaseManager, get_db_manager
else:
    from ..config import RiskConfig, TradingConfig
    from ..brokers.base import BaseBroker, Position
    from ..utils.database import DatabaseManager, get_db_manager


@dataclass
class RiskMetrics:
    """Risk metrics snapshot"""
    current_capital: float
    peak_capital: float
    daily_pnl: float
    max_daily_loss: float
    max_drawdown: float
    max_positions: int
    current_positions: int
    max_trades: int
    current_trades: int
    risk_per_trade: float
    
    @property
    def daily_loss_percent(self) -> float:
        return (self.daily_pnl / self.current_capital) * 100 if self.current_capital > 0 else 0
    
    @property
    def drawdown_percent(self) -> float:
        return ((self.peak_capital - self.current_capital) / self.peak_capital) * 100 if self.peak_capital > 0 else 0


class RiskManager:
    """
    Manages all risk controls and enforces trading rules
    Uses DatabaseManager for persistent P&L tracking across restarts
    """
    
    def __init__(self, broker: BaseBroker, config: RiskConfig = None):
        self.broker = broker
        self.config = config or RiskConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # Initialize DatabaseManager for P&L persistence
        self.db_manager: DatabaseManager = get_db_manager()
        
        # Get today's P&L from database (persists across restarts)
        self.daily_pnl = self.db_manager.get_daily_pnl()
        self.logger.info(f"Loaded daily P&L from database: {self.daily_pnl}")
        
        # State tracking
        self.initial_capital = self.config.INITIAL_CAPITAL
        self.peak_capital = self.initial_capital
        self.current_capital = self.initial_capital
        self.daily_trades = 0
        self.open_positions_count = 0
        
        # Trading halt flags
        self.trading_halted = False
        self.halt_reason = ""
        
        # Check if limits already breached from previous session
        self._check_limits_from_db()
    
    def _check_limits_from_db(self):
        """Check if loss/profit limits were already breached in this session"""
        # Check 1% loss limit
        loss_limit = self.initial_capital * 0.01  # 1%
        if self.daily_pnl <= -loss_limit:
            self.trading_halted = True
            self.halt_reason = f"Daily loss limit already breached: {self.daily_pnl:.2f}"
            self.logger.warning(self.halt_reason)
            return
        
        # Check 5% profit target
        profit_target = self.initial_capital * 0.05  # 5%
        if self.daily_pnl >= profit_target:
            self.logger.info(f"Daily profit target already reached: {self.daily_pnl:.2f}")
        
    def update_capital(self, capital: float):
        """Update current capital"""
        self.current_capital = capital
        if capital > self.peak_capital:
            self.peak_capital = capital
    
    def update_daily_pnl(self, pnl: float):
        """Update daily P&L and persist to database"""
        self.daily_pnl = pnl
        # P&L is saved to database when trades are closed via DatabaseManager
    
    def get_daily_pnl(self) -> float:
        """Get current daily P&L from database"""
        return self.db_manager.get_daily_pnl()
        
    def increment_trade_count(self):
        """Increment daily trade count"""
        self.daily_trades += 1
        
    def update_position_count(self, count: int):
        """Update open position count"""
        self.open_positions_count = count
    
    def can_open_position(self) -> Tuple[bool, str]:
        """
        Check if a new position can be opened
        Enforces 1% loss limit and 5% profit limit from database
        
        Returns:
            (can_trade, reason)
        """
        # Check if trading is halted
        if self.trading_halted:
            return False, f"Trading halted: {self.halt_reason}"
        
        # Get latest P&L from database (may have changed since init)
        self.daily_pnl = self.db_manager.get_daily_pnl()
        
        # Check 1% loss limit
        loss_limit = self.initial_capital * 0.01  # 1% of capital
        if self.daily_pnl <= -loss_limit:
            self.trading_halted = True
            self.halt_reason = f"Daily loss limit (1%) reached: ₹{self.daily_pnl:.2f}"
            self.logger.warning(self.halt_reason)
            return False, self.halt_reason
        
        # Check 5% profit target (informational only, don't halt)
        profit_target = self.initial_capital * 0.05  # 5% of capital
        if self.daily_pnl >= profit_target:
            self.logger.info(f"Daily profit target (5%) reached: ₹{self.daily_pnl:.2f}")
            # Don't halt on profit, just log it
        
        # Check drawdown limit
        drawdown = (self.peak_capital - self.current_capital) / self.peak_capital * 100 if self.peak_capital > 0 else 0
        if drawdown >= self.config.MAX_DRAWDOWN_PERCENT:
            self.trading_halted = True
            self.halt_reason = f"Max drawdown reached: {drawdown:.2f}%"
            return False, self.halt_reason
        
        # Check position limit
        if self.open_positions_count >= self.config.MAX_POSITIONS:
            return False, "Maximum positions reached"
        
        # Check daily trade limit
        if self.daily_trades >= self.config.MAX_DAILY_TRADES:
            return False, "Maximum daily trades reached"
        
        return True, "OK"
    
    def calculate_position_size(self, price: float, 
                               stop_loss_percent: float = None) -> int:
        """
        Calculate safe position size based on risk rules
        
        Args:
            price: Current price
            stop_loss_percent: Stop loss percentage
            
        Returns:
            Number of shares/contracts
        """
        if stop_loss_percent is None:
            stop_loss_percent = self.config.STOP_LOSS_PERCENT
        
        # Maximum position value (10% of capital)
        max_position_value = self.current_capital * (self.config.MAX_POSITION_SIZE_PERCENT / 100)
        
        # Risk amount (2% of capital per trade)
        risk_amount = self.current_capital * (self.config.MAX_RISK_PER_TRADE_PERCENT / 100)
        
        # Risk per share
        risk_per_share = price * (stop_loss_percent / 100)
        
        # Calculate quantity based on risk
        if risk_per_share > 0:
            risk_quantity = int(risk_amount / risk_per_share)
        else:
            risk_quantity = 0
        
        # Calculate quantity based on max position value
        value_quantity = int(max_position_value / price)
        
        # Use smaller quantity
        quantity = min(risk_quantity, value_quantity)
        
        # Minimum quantity check
        min_quantity = 1
        if price * min_quantity < 500:  # Min order value
            min_quantity = int(500 / price) + 1
            
        return max(quantity, min_quantity)
    
    def validate_trade(self, symbol: str, exchange: str, 
                       quantity: int, price: float) -> Tuple[bool, str]:
        """
        Validate a trade against all risk rules
        
        Args:
            symbol: Trading symbol
            exchange: Exchange
            quantity: Number of shares
            price: Price
            
        Returns:
            (is_valid, reason)
        """
        # Check can open position
        can_trade, reason = self.can_open_position()
        if not can_trade:
            return False, reason
        
        # Check position size limits
        position_value = quantity * price
        max_position_value = self.current_capital * (self.config.MAX_POSITION_SIZE_PERCENT / 100)
        
        if position_value > max_position_value:
            return False, f"Position size exceeds limit: {position_value:.2f} > {max_position_value:.2f}"
        
        # Check minimum order value
        if position_value < 500:
            return False, f"Position size below minimum: {position_value:.2f}"
        
        return True, "OK"
    
    def check_stop_loss(self, entry_price: float, current_price: float,
                       is_long: bool) -> Tuple[bool, str]:
        """
        Check if stop loss is hit
        
        Args:
            entry_price: Entry price
            current_price: Current price
            is_long: Whether position is long
            
        Returns:
            (stop_hit, reason)
        """
        stop_price = entry_price * (1 - self.config.STOP_LOSS_PERCENT / 100) if is_long \
                    else entry_price * (1 + self.config.STOP_LOSS_PERCENT / 100)
        
        if is_long and current_price <= stop_price:
            return True, "STOP_LOSS"
        elif not is_long and current_price >= stop_price:
            return True, "STOP_LOSS"
        
        return False, ""
    
    def check_take_profit(self, entry_price: float, current_price: float,
                         is_long: bool) -> Tuple[bool, str]:
        """
        Check if take profit target is hit
        
        Args:
            entry_price: Entry price
            current_price: Current price
            is_long: Whether position is long
            
        Returns:
            (target_hit, reason)
        """
        target_price = entry_price * (1 + self.config.TARGET_PROFIT_PERCENT / 100) if is_long \
                     else entry_price * (1 - self.config.TARGET_PROFIT_PERCENT / 100)
        
        if is_long and current_price >= target_price:
            return True, "TAKE_PROFIT"
        elif not is_long and current_price <= target_price:
            return True, "TAKE_PROFIT"
        
        return False, ""
    
    def get_risk_metrics(self) -> RiskMetrics:
        """Get current risk metrics"""
        return RiskMetrics(
            current_capital=self.current_capital,
            peak_capital=self.peak_capital,
            daily_pnl=self.daily_pnl,
            max_daily_loss=self.initial_capital * (self.config.MAX_DAILY_LOSS_PERCENT / 100),
            max_drawdown=self.peak_capital * (self.config.MAX_DRAWDOWN_PERCENT / 100),
            max_positions=self.config.MAX_POSITIONS,
            current_positions=self.open_positions_count,
            max_trades=self.config.MAX_DAILY_TRADES,
            current_trades=self.daily_trades,
            risk_per_trade=self.current_capital * (self.config.MAX_RISK_PER_TRADE_PERCENT / 100)
        )
    
    def record_trade_closed(self, trade_id: int, pnl: float):
        """Record a closed trade to update daily P&L in database"""
        # P&L is already saved in DatabaseManager when trade is closed
        # This method refreshes the daily_pnl from database
        self.daily_pnl = self.db_manager.get_daily_pnl()
        self.daily_trades += 1
        self.logger.info(f"Trade closed. Daily P&L: ₹{self.daily_pnl:.2f}, Trades: {self.daily_trades}")
    
    def reset_daily(self):
        """
        Reset daily counters
        Note: Does NOT reset P&L - P&L persists across sessions via database
        """
        self.daily_trades = 0
        self.open_positions_count = 0
        self.trading_halted = False
        self.halt_reason = ""
        # Note: We don't reset daily_pnl here because it comes from the database
    
    def halt_trading(self, reason: str):
        """Manually halt trading"""
        self.trading_halted = True
        self.halt_reason = reason
        self.logger.warning(f"Trading halted: {reason}")
    
    def resume_trading(self):
        """Resume trading"""
        self.trading_halted = False
        self.halt_reason = ""
        self.logger.info("Trading resumed")
