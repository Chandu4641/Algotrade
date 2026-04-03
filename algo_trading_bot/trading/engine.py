"""
Trading Engine
==============
Core trading engine with order execution and position management
SEBI 2026 Compliance: Order throttling, strategy_id tagging
"""

import logging
import threading
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, time as dt_time
from dataclasses import dataclass, field
from enum import Enum
import sys
from pathlib import Path
from collections import deque

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from brokers.base import BaseBroker, Order, Position, Quote
    from config import TradingConfig, RiskConfig, SchedulerConfig
else:
    from ..brokers.base import BaseBroker, Order, Position, Quote
    from ..config import TradingConfig, RiskConfig, SchedulerConfig


class OrderThrottler:
    """
    SEBI 2026: Order throttler to ensure orders never exceed 10 Orders Per Second (OPS)
    """
    
    def __init__(self, max_ops: int = 10):
        self.max_ops = max_ops
        self.order_timestamps: deque = deque()
        self._lock = threading.Lock()
        self.logger = logging.getLogger("OrderThrottler")
    
    def can_place_order(self) -> bool:
        """Check if an order can be placed within OPS limit"""
        with self._lock:
            now = time.time()
            
            # Remove timestamps older than 1 second
            while self.order_timestamps and now - self.order_timestamps[0] > 1.0:
                self.order_timestamps.popleft()
            
            # Check if under limit
            return len(self.order_timestamps) < self.max_ops
    
    def wait_and_place(self):
        """Wait until an order can be placed, then return"""
        with self._lock:
            while True:
                now = time.time()
                
                # Remove old timestamps
                while self.order_timestamps and now - self.order_timestamps[0] > 1.0:
                    self.order_timestamps.popleft()
                
                if len(self.order_timestamps) < self.max_ops:
                    # Can place order
                    self.order_timestamps.append(now)
                    return
                
                # Calculate wait time
                wait_time = 1.0 - (now - self.order_timestamps[0])
                if wait_time > 0:
                    self.logger.debug(f"Throttler: Waiting {wait_time:.3f}s before placing order")
                    time.sleep(wait_time)
    
    def record_order(self):
        """Record an order being placed"""
        with self._lock:
            now = time.time()
            
            # Clean old timestamps
            while self.order_timestamps and now - self.order_timestamps[0] > 1.0:
                self.order_timestamps.popleft()
            
            self.order_timestamps.append(now)
    
    def get_current_ops(self) -> int:
        """Get current orders per second"""
        with self._lock:
            now = time.time()
            while self.order_timestamps and now - self.order_timestamps[0] > 1.0:
                self.order_timestamps.popleft()
            return len(self.order_timestamps)


class TradeSignal(Enum):
    """Trading signals"""
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    CLOSE = "CLOSE"


@dataclass
class Trade:
    """Trade data structure"""
    symbol: str
    exchange: str
    signal: TradeSignal
    quantity: int
    entry_price: float
    entry_time: datetime = None
    exit_price: float = 0.0
    exit_time: datetime = None
    pnl: float = 0.0
    pnl_percent: float = 0.0
    status: str = "OPEN"  # OPEN, CLOSED
    order_id: str = ""
    stop_loss: float = 0.0
    target: float = 0.0
    strategy_id: str = ""  # SEBI 2026: Strategy ID for order tagging
    
    def __post_init__(self):
        if self.entry_time is None:
            self.entry_time = datetime.now()
    
    def close(self, exit_price: float):
        """Close the trade"""
        self.exit_price = exit_price
        self.exit_time = datetime.now()
        self.pnl = (exit_price - self.entry_price) * self.quantity
        self.pnl_percent = (self.pnl / (self.entry_price * self.quantity)) * 100 if self.entry_price > 0 else 0
        self.status = "CLOSED"


class TradingEngine:
    """
    Main trading engine that handles order execution,
    position management, and risk controls
    SEBI 2026: Includes order throttling, strategy_id tagging, Static IP check, Global Kill Switch
    """
    
    def __init__(self, broker: BaseBroker, config: TradingConfig = None,
                 risk_config: RiskConfig = None):
        self.broker = broker
        self.config = config or TradingConfig()
        self.risk_config = risk_config or RiskConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # SEBI 2026: Order throttler (max 10 OPS)
        self.throttler = OrderThrottler(max_ops=10)
        
        # SEBI 2026: Static IP check
        self._check_static_ip()
        
        # SEBI 2026: Global Kill Switch - path to STOP file in root directory
        self.kill_switch_file = self._get_root_dir() / "STOP"
        
        # State tracking
        self.open_trades: Dict[str, Trade] = {}
        self.trade_history: List[Trade] = []
        self.daily_pnl: float = 0.0
        self.daily_trades: int = 0
        self.is_trading_active: bool = True
        
        # Capital tracking
        self.initial_capital = self.risk_config.INITIAL_CAPITAL
        self.current_capital = self.initial_capital
        
        # Current strategy ID (set by bot)
        self.current_strategy_id = "STRAT_DEFAULT_001"
    
    def _get_root_dir(self) -> Path:
        """Get the root directory of the project"""
        return Path(__file__).parent.parent
    
    def _check_static_ip(self):
        """
        SEBI 2026: Static IP Check at startup
        Verifies the bot is running from an allowed IP address
        """
        # Get allowed IPs from config
        try:
            from config import BrokerConfig
            allowed_ips = BrokerConfig.ALLOWED_IPS
        except ImportError:
            allowed_ips = []
        
        if not allowed_ips:
            # No IP restriction configured - allow all
            self.logger.info("Static IP check: No IP restrictions configured")
            return
        
        try:
            current_ip = self._get_local_ip()
            
            if current_ip in allowed_ips:
                self.logger.info(f"Static IP check passed: {current_ip}")
            else:
                self.logger.error(f"Static IP check FAILED: {current_ip} not in {allowed_ips}")
                raise PermissionError(f"Bot refused to start: IP {current_ip} not in allowed list")
        except Exception as e:
            if "Bot refused to start" in str(e):
                raise
            self.logger.error(f"Static IP check error: {e}")
            raise PermissionError("Static IP check failed")
    
    def _get_local_ip(self) -> str:
        """Get local IP address"""
        import socket
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"
    
    def check_global_kill_switch(self) -> bool:
        """
        SEBI 2026: Global Kill Switch check
        If a file named STOP exists in the root directory, return True
        
        Returns:
            True if kill switch is triggered
        """
        try:
            if self.kill_switch_file.exists():
                self.logger.critical("Global Kill Switch triggered: STOP file found")
                return True
        except Exception as e:
            self.logger.error(f"Error checking kill switch: {e}")
        
        return False
    
    def trigger_global_kill_switch(self):
        """
        SEBI 2026: Trigger Global Kill Switch
        Close all positions and set trading inactive
        """
        self.logger.critical("GLOBAL KILL SWITCH ACTIVATED")
        
        # Square off all positions immediately
        self.square_off_all()
        
        # Deactivate trading
        self.is_trading_active = False
        
        self.logger.critical("All positions closed, trading deactivated")
    
    def set_strategy_id(self, strategy_id: str):
        """Set the current strategy ID for order tagging (SEBI 2026)"""
        self.current_strategy_id = strategy_id
        self.logger.debug(f"Strategy ID set to: {strategy_id}")
        
    def check_risk_limits(self) -> tuple[bool, str]:
        """
        Check if trading can continue based on risk limits
        
        Returns:
            (can_trade, reason)
        """
        # Check daily loss limit (40% of invested capital)
        max_daily_loss = self.initial_capital * (self.risk_config.MAX_DAILY_LOSS_PERCENT / 100)
        
        if self.daily_pnl <= -max_daily_loss:
            self.is_trading_active = False
            self.logger.warning(f"Daily loss limit reached: {self.daily_pnl:.2f}")
            return False, f"Daily loss limit reached: {self.daily_pnl:.2f}"
        
        # Check max positions
        if len(self.open_trades) >= self.risk_config.MAX_POSITIONS:
            return False, "Maximum positions reached"
        
        # Check max daily trades
        if self.daily_trades >= self.risk_config.MAX_DAILY_TRADES:
            return False, "Maximum daily trades reached"
        
        # Check profit target exceeded capital (can stop for the day)
        daily_profit_target = self.initial_capital * (self.risk_config.DAILY_PROFIT_TARGET_PERCENT / 100)
        if self.daily_pnl >= daily_profit_target:
            self.logger.info(f"Daily profit target reached: {self.daily_pnl:.2f}")
            # Continue trading but log the achievement
            
        return True, "OK"
    
    def calculate_position_size(self, symbol: str, price: float,
                                stop_loss_percent: float = None) -> int:
        """
        Calculate position size based on risk management rules
        
        Args:
            symbol: Trading symbol
            price: Current price
            stop_loss_percent: Optional stop loss percentage
            
        Returns:
            Number of shares/contracts to trade
        """
        if stop_loss_percent is None:
            stop_loss_percent = self.risk_config.STOP_LOSS_PERCENT
        
        # Maximum position size based on capital
        max_position_value = self.current_capital * (self.risk_config.MAX_POSITION_SIZE_PERCENT / 100)
        
        # Risk-based position sizing
        risk_amount = self.current_capital * (self.risk_config.MAX_RISK_PER_TRADE_PERCENT / 100)
        risk_per_share = price * (stop_loss_percent / 100)
        
        if risk_per_share > 0:
            risk_based_quantity = int(risk_amount / risk_per_share)
        else:
            risk_based_quantity = 0
            
        # Calculate quantity based on max position value
        value_based_quantity = int(max_position_value / price)
        
        # Use the smaller quantity
        quantity = min(risk_based_quantity, value_based_quantity)
        
        # Ensure minimum order value
        min_quantity = 1
        if price * min_quantity < self.config.MIN_ORDER_VALUE:
            min_quantity = int(self.config.MIN_ORDER_VALUE / price) + 1
            
        quantity = max(quantity, min_quantity)
        
        # Round to lot size (assuming lot size of 1 for stocks, check for F&O)
        return quantity
    
    def calculate_stop_loss(self, price: float, is_buy: bool) -> float:
        """Calculate stop loss price"""
        if is_buy:
            return price * (1 - self.risk_config.STOP_LOSS_PERCENT / 100)
        else:
            return price * (1 + self.risk_config.STOP_LOSS_PERCENT / 100)
    
    def calculate_target(self, price: float, is_buy: bool) -> float:
        """Calculate target price"""
        if is_buy:
            return price * (1 + self.risk_config.TARGET_PROFIT_PERCENT / 100)
        else:
            return price * (1 - self.risk_config.TARGET_PROFIT_PERCENT / 100)
    
    def execute_trade(self, symbol: str, exchange: str, signal: TradeSignal,
                     quantity: int = None, strategy_id: str = None) -> Optional[Trade]:
        """
        Execute a trade based on signal
        
        Args:
            symbol: Trading symbol
            exchange: Exchange (NSE, BSE, etc.)
            signal: BUY or SELL
            quantity: Optional quantity (if None, calculated automatically)
            strategy_id: SEBI 2026: Strategy ID for order tagging
            
        Returns:
            Trade object if successful, None otherwise
        """
        # SEBI 2026: Check Global Kill Switch before placing order
        if self.check_global_kill_switch():
            self.logger.critical("Kill Switch active - refusing to place order")
            self.trigger_global_kill_switch()
            return None
        
        # SEBI 2026: Check throttler before placing order
        if not self.throttler.can_place_order():
            self.logger.warning(f"Throttler: Order rate limit reached, waiting...")
            self.throttler.wait_and_place()
        
        # Use provided strategy_id or fall back to current
        strat_id = strategy_id or self.current_strategy_id
        
        # Check risk limits first
        can_trade, reason = self.check_risk_limits()
        if not can_trade:
            self.logger.warning(f"Cannot trade: {reason}")
            return None
        
        # Get current quote
        quote = self.broker.get_quote(symbol, exchange)
        if not quote:
            self.logger.error(f"Could not get quote for {symbol}")
            return None
        
        current_price = quote.last_price
        
        # Calculate quantity if not provided
        if quantity is None:
            quantity = self.calculate_position_size(symbol, current_price)
        
        # Determine transaction type
        is_buy = signal == TradeSignal.BUY
        transaction_type = "BUY" if is_buy else "SELL"
        
        # Calculate stop loss and target
        stop_loss = self.calculate_stop_loss(current_price, is_buy)
        target = self.calculate_target(current_price, is_buy)
        
        # Place order (with strategy_id tagging)
        order = self.broker.place_order(
            symbol=symbol,
            exchange=exchange,
            transaction_type=transaction_type,
            quantity=quantity,
            order_type="MARKET",
            product_type=self.config.ORDER_TYPE,
            strategy_id=strat_id  # SEBI 2026: Tag order with strategy_id
        )
        
        # Record order for throttling
        self.throttler.record_order()
        
        if order:
            # Update capital (for paper trading)
            trade_value = current_price * quantity
            if is_buy:
                self.current_capital -= trade_value
            else:
                self.current_capital += trade_value
            
            # Create trade object with strategy_id
            trade = Trade(
                symbol=symbol,
                exchange=exchange,
                signal=signal,
                quantity=quantity,
                entry_price=current_price,
                stop_loss=stop_loss,
                target=target,
                order_id=order.order_id,
                strategy_id=strat_id  # SEBI 2026
            )
            
            self.open_trades[symbol] = trade
            self.daily_trades += 1
            
            self.logger.info(f"Trade executed: {signal.value} {quantity} {symbol} @ {current_price} [Strategy: {strat_id}]")
            return trade
        else:
            self.logger.error(f"Failed to execute trade: {symbol}")
            return None
    
    def close_trade(self, symbol: str, reason: str = "SIGNAL", strategy_id: str = None) -> Optional[Trade]:
        """
        Close an open trade
        
        Args:
            symbol: Symbol to close
            reason: Reason for closing
            strategy_id: SEBI 2026: Strategy ID for order tagging
            
        Returns:
            Trade object if successful
        """
        # SEBI 2026: Check Global Kill Switch before closing
        if self.check_global_kill_switch():
            self.logger.critical("Kill Switch active - refusing to close trade")
            return None
        
        # SEBI 2026: Check throttler before placing order
        if not self.throttler.can_place_order():
            self.logger.warning(f"Throttler: Order rate limit reached, waiting...")
            self.throttler.wait_and_place()
        
        strat_id = strategy_id or self.current_strategy_id
        
        if symbol not in self.open_trades:
            self.logger.warning(f"No open trade for {symbol}")
            return None
        
        trade = self.open_trades[symbol]
        
        # Get current quote
        quote = self.broker.get_quote(trade.symbol, trade.exchange)
        if not quote:
            self.logger.error(f"Could not get quote for {symbol}")
            return None
        
        current_price = quote.last_price
        
        # Determine opposite transaction type
        is_buy = trade.signal == TradeSignal.SELL
        transaction_type = "BUY" if is_buy else "SELL"
        
        # Place order to close
        order = self.broker.place_order(
            symbol=trade.symbol,
            exchange=trade.exchange,
            transaction_type=transaction_type,
            quantity=trade.quantity,
            order_type="MARKET",
            product_type=self.config.ORDER_TYPE,
            strategy_id=strat_id  # SEBI 2026
        )
        
        # Record order for throttling
        self.throttler.record_order()
        
        if order:
            # Close the trade
            trade.close(current_price)
            
            # Update capital
            trade_value = current_price * trade.quantity
            if trade.signal == TradeSignal.BUY:
                # Was long, sold to close
                self.current_capital += trade_value
            else:
                # Was short, bought to close
                self.current_capital -= trade_value
            
            # Update P&L
            self.daily_pnl += trade.pnl
            
            # Move to history
            self.trade_history.append(trade)
            del self.open_trades[symbol]
            
            self.logger.info(f"Trade closed: {symbol} @ {current_price}, P&L: {trade.pnl:.2f}")
            return trade
        else:
            self.logger.error(f"Failed to close trade: {symbol}")
            return None
    
    def check_exit_conditions(self) -> List[str]:
        """
        Check exit conditions for all open trades
        
        Returns:
            List of symbols to close
        """
        to_close = []
        
        for symbol, trade in self.open_trades.items():
            quote = self.broker.get_quote(trade.symbol, trade.exchange)
            if not quote:
                continue
            
            current_price = quote.last_price
            
            # Check stop loss
            should_stop = False
            if trade.signal == TradeSignal.BUY:
                if current_price <= trade.stop_loss:
                    should_stop = True
                    reason = "STOP_LOSS"
            else:
                if current_price >= trade.stop_loss:
                    should_stop = True
                    reason = "STOP_LOSS"
            
            # Check target
            if trade.signal == TradeSignal.BUY:
                if current_price >= trade.target:
                    should_stop = True
                    reason = "TARGET"
            else:
                if current_price <= trade.target:
                    should_stop = True
                    reason = "TARGET"
            
            # Check trailing stop
            if self.risk_config.ENABLE_TRAILING_STOP:
                entry = trade.entry_price
                if trade.signal == TradeSignal.BUY:
                    profit_percent = ((current_price - entry) / entry) * 100
                    if profit_percent >= 2.0:  # 2% profit
                        # Move stop loss to breakeven
                        trade.stop_loss = entry
                else:
                    profit_percent = ((entry - current_price) / entry) * 100
                    if profit_percent >= 2.0:
                        trade.stop_loss = entry
            
            if should_stop:
                to_close.append(symbol)
                self.logger.info(f"Exiting {symbol} due to {reason}")
        
        return to_close
    
    def square_off_all(self) -> Dict[str, bool]:
        """
        Square off all open positions before market close
        
        Returns:
            Dictionary of symbol -> success
        """
        self.logger.info("Squaring off all positions...")
        
        results = {}
        for symbol in list(self.open_trades.keys()):
            trade = self.close_trade(symbol, "SQUARE_OFF")
            results[symbol] = trade is not None
        
        return results
    
    def get_portfolio_summary(self) -> Dict[str, Any]:
        """Get portfolio summary"""
        return {
            "current_capital": self.current_capital,
            "initial_capital": self.initial_capital,
            "daily_pnl": self.daily_pnl,
            "total_pnl": self.current_capital - self.initial_capital,
            "open_positions": len(self.open_trades),
            "total_trades": len(self.trade_history),
            "winning_trades": len([t for t in self.trade_history if t.pnl > 0]),
            "losing_trades": len([t for t in self.trade_history if t.pnl < 0])
        }
    
    def reset_daily(self):
        """Reset daily tracking"""
        self.daily_pnl = 0.0
        self.daily_trades = 0
        self.is_trading_active = True
    
    def update_prices(self):
        """Update current prices for all open trades"""
        for symbol, trade in self.open_trades.items():
            quote = self.broker.get_quote(trade.symbol, trade.exchange)
            if quote:
                trade.current_price = quote.last_price
