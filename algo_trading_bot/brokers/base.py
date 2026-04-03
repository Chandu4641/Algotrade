"""
Base Broker Class
=================
Abstract interface for all broker implementations
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from datetime import datetime
import logging


@dataclass
class Order:
    """Order data structure"""
    order_id: str
    symbol: str
    exchange: str
    transaction_type: str  # BUY or SELL
    quantity: int
    price: float
    order_type: str  # MARKET, LIMIT, SL, SL-M
    product_type: str  # MIS, CNC, NRML
    status: str  # PENDING, COMPLETED, CANCELLED, REJECTED
    average_price: float = 0.0
    filled_quantity: int = 0
    pending_quantity: int = 0
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


@dataclass
class Position:
    """Position data structure"""
    symbol: str
    exchange: str
    quantity: int
    average_price: float
    current_price: float
    pnl: float
    pnl_percent: float
    product_type: str
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


@dataclass
class Portfolio:
    """Portfolio data structure"""
    total_value: float
    available_cash: float
    invested: float
    today_pnl: float
    total_pnl: float
    positions: List[Position]
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


@dataclass
class Quote:
    """Quote data structure"""
    symbol: str
    exchange: str
    last_price: float
    open: float
    high: float
    low: float
    close: float
    volume: int
    bid: float
    ask: float
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class BaseBroker(ABC):
    """
    Abstract base class for broker implementations
    All broker connectors must inherit from this class
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Initialize broker with configuration
        
        Args:
            config: Dictionary containing broker credentials
        """
        self.config = config
        self.logger = logging.getLogger(self.__class__.__name__)
        self.is_connected = False
        self.access_token = None
        
    @abstractmethod
    def connect(self) -> bool:
        """
        Connect to broker API
        
        Returns:
            True if connected successfully
        """
        pass
    
    @abstractmethod
    def disconnect(self) -> bool:
        """
        Disconnect from broker API
        
        Returns:
            True if disconnected successfully
        """
        pass
    
    @abstractmethod
    def get_quote(self, symbol: str, exchange: str = "NSE") -> Optional[Quote]:
        """
        Get quote for a symbol
        
        Args:
            symbol: Trading symbol
            exchange: Exchange (NSE, BSE, NFO, etc.)
            
        Returns:
            Quote object or None
        """
        pass
    
    @abstractmethod
    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        """
        Get quotes for multiple symbols
        
        Args:
            symbols: List of trading symbols
            exchange: Exchange (NSE, BSE, NFO, etc.)
            
        Returns:
            Dictionary of symbol -> Quote
        """
        pass
    
    @abstractmethod
    def place_order(self, symbol: str, exchange: str, transaction_type: str,
                    quantity: int, order_type: str = "MARKET",
                    product_type: str = "MIS", price: float = 0.0,
                    strategy_id: str = "") -> Optional[Order]:
        """
        Place an order
        
        Args:
            symbol: Trading symbol
            exchange: Exchange (NSE, BSE, NFO, etc.)
            transaction_type: BUY or SELL
            quantity: Number of shares/contracts
            order_type: MARKET, LIMIT, SL, SL-M
            product_type: MIS, CNC, NRML
            price: Limit price (for LIMIT orders)
            strategy_id: SEBI 2026: Strategy ID for order tagging
            
        Returns:
            Order object or None
        """
        pass
    
    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """
        Cancel an order
        
        Args:
            order_id: Order ID to cancel
            
        Returns:
            True if cancelled successfully
        """
        pass
    
    @abstractmethod
    def get_order_status(self, order_id: str) -> Optional[Order]:
        """
        Get order status
        
        Args:
            order_id: Order ID
            
        Returns:
            Order object or None
        """
        pass
    
    @abstractmethod
    def get_positions(self) -> List[Position]:
        """
        Get all current positions
        
        Returns:
            List of Position objects
        """
        pass
    
    @abstractmethod
    def get_portfolio(self) -> Portfolio:
        """
        Get portfolio summary
        
        Returns:
            Portfolio object
        """
        pass
    
    @abstractmethod
    def get_order_history(self, from_date: datetime = None, 
                         to_date: datetime = None) -> List[Order]:
        """
        Get order history
        
        Args:
            from_date: Start date
            to_date: End date
            
        Returns:
            List of Order objects
        """
        pass
    
    @abstractmethod
    def get_trade_history(self, from_date: datetime = None,
                         to_date: datetime = None) -> List[Order]:
        """
        Get trade history (filled orders)
        
        Args:
            from_date: Start date
            to_date: End date
            
        Returns:
            List of Order objects (completed orders)
        """
        pass
    
    def square_off_all_positions(self) -> Dict[str, bool]:
        """
        Square off all open positions
        
        Returns:
            Dictionary of symbol -> success
        """
        positions = self.get_positions()
        results = {}
        
        for position in positions:
            if position.quantity != 0:
                transaction_type = "SELL" if position.quantity > 0 else "BUY"
                order = self.place_order(
                    symbol=position.symbol,
                    exchange=position.exchange,
                    transaction_type=transaction_type,
                    quantity=abs(position.quantity),
                    order_type="MARKET",
                    product_type=position.product_type
                )
                results[position.symbol] = order is not None
            else:
                results[position.symbol] = True
                
        return results
    
    def get_holdings(self) -> List[Dict[str, Any]]:
        """
        Get holdings (delivery positions)
        
        Returns:
            List of holdings
        """
        return []
    
    def get_margin(self) -> Dict[str, float]:
        """
        Get available margin
        
        Returns:
            Dictionary with margin details
        """
        return {"available": 0.0, "used": 0.0, "total": 0.0}
    
    @abstractmethod
    def get_historical_candles(self, symbol: str, exchange: str,
                               from_date: datetime, to_date: datetime,
                               interval: str = "5minute") -> List[Dict]:
        """
        Get historical candle data for signals and analysis
        SEBI 2026: Required for signal generation
        
        Args:
            symbol: Trading symbol
            exchange: Exchange (NSE, BSE, NFO, etc.)
            from_date: Start date
            to_date: End date
            interval: Candle interval (1minute, 5minute, 15minute, 1hour, 1day)
            
        Returns:
            List of OHLCV dictionaries
        """
        pass
