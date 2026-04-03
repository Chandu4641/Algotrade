"""
Position Sizer
==============
Dynamic position sizing based on account balance and risk
"""

import logging
from typing import Optional, Dict
import sys
from pathlib import Path

# Handle imports for script vs module
if __name__ == '__main__' or '.risk.' not in __name__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import RiskConfig
    from brokers.base import BaseBroker
else:
    from ..config import RiskConfig
    from ..brokers.base import BaseBroker


class PositionSizer:
    """
    Calculates optimal position size based on:
    - Account balance
    - Risk per trade
    - Stop loss distance
    - Maximum position limits
    """
    
    def __init__(self, broker: BaseBroker, config: RiskConfig = None):
        self.broker = broker
        self.config = config or RiskConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
    def calculate_fixed_quantity(self, price: float) -> int:
        """
        Calculate fixed quantity based on max position size
        
        Args:
            price: Current price
            
        Returns:
            Number of shares/contracts
        """
        # Get available capital
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        # Maximum position as percentage of capital
        max_position_value = available_capital * (self.config.MAX_POSITION_SIZE_PERCENT / 100)
        
        # Calculate quantity
        quantity = int(max_position_value / price)
        
        # Ensure minimum
        min_quantity = 1
        if price * min_quantity < self.config.MIN_ORDER_VALUE:
            min_quantity = int(self.config.MIN_ORDER_VALUE / price) + 1
            
        return max(quantity, min_quantity)
    
    def calculate_risk_based(self, price: float, stop_loss_percent: float) -> int:
        """
        Calculate quantity based on fixed risk per trade
        
        Args:
            price: Current price
            stop_loss_percent: Stop loss percentage
            
        Returns:
            Number of shares/contracts
        """
        # Get available capital
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        # Risk amount (2% of capital)
        risk_amount = available_capital * (self.config.MAX_RISK_PER_TRADE_PERCENT / 100)
        
        # Risk per share
        risk_per_share = price * (stop_loss_percent / 100)
        
        if risk_per_share <= 0:
            return 0
            
        # Calculate quantity
        quantity = int(risk_amount / risk_per_share)
        
        # Ensure minimum
        min_quantity = 1
        if price * min_quantity < self.config.MIN_ORDER_VALUE:
            min_quantity = int(self.config.MIN_ORDER_VALUE / price) + 1
            
        return max(quantity, min_quantity)
    
    def calculate_kelly_criterion(self, price: float, win_rate: float,
                                  avg_win: float, avg_loss: float) -> int:
        """
        Calculate position size using Kelly Criterion
        
        Args:
            price: Current price
            win_rate: Win rate (0-1)
            avg_win: Average win amount
            avg_loss: Average loss amount
            
        Returns:
            Number of shares/contracts
        """
        # Kelly formula: f* = (bp - q) / b
        # where b = odds, p = win rate, q = loss rate
        
        if avg_loss == 0 or win_rate >= 1:
            return self.calculate_fixed_quantity(price)
            
        b = avg_win / avg_loss
        p = win_rate
        q = 1 - p
        
        kelly_fraction = (b * p - q) / b
        
        # Cap at 20% (half-Kelly is safer)
        kelly_fraction = min(kelly_fraction, 0.20)
        
        if kelly_fraction <= 0:
            return self.calculate_fixed_quantity(price)
            
        # Get available capital
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        # Calculate position
        position_value = available_capital * kelly_fraction
        quantity = int(position_value / price)
        
        # Ensure minimum
        min_quantity = 1
        if price * min_quantity < self.config.MIN_ORDER_VALUE:
            min_quantity = int(self.config.MIN_ORDER_VALUE / price) + 1
            
        return max(quantity, min_quantity)
    
    def calculate_volatility_adjusted(self, price: float, 
                                       atr_percent: float) -> int:
        """
        Adjust position size based on volatility (ATR)
        
        Args:
            price: Current price
            atr_percent: ATR as percentage of price
            
        Returns:
            Number of shares/contracts
        """
        # Get available capital
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        # Target risk per trade
        target_risk = self.config.MAX_RISK_PER_TRADE_PERCENT / 100
        
        # Adjust based on volatility
        # Higher volatility = smaller position
        if atr_percent > 0:
            volatility_multiplier = min(target_risk / (atr_percent / 100), 1.0)
        else:
            volatility_multiplier = 1.0
            
        # Calculate position
        position_value = available_capital * volatility_multiplier
        quantity = int(position_value / price)
        
        # Ensure minimum
        min_quantity = 1
        if price * min_quantity < self.config.MIN_ORDER_VALUE:
            min_quantity = int(self.config.MIN_ORDER_VALUE / price) + 1
            
        return max(quantity, min_quantity)
    
    def calculate_optimal(self, price: float, stop_loss_percent: float = None,
                         atr_percent: float = None) -> int:
        """
        Calculate optimal position size using multiple factors
        
        Args:
            price: Current price
            stop_loss_percent: Optional stop loss percentage
            atr_percent: Optional ATR percentage
            
        Returns:
            Number of shares/contracts
        """
        if stop_loss_percent is None:
            stop_loss_percent = self.config.STOP_LOSS_PERCENT
            
        # Method 1: Risk-based sizing
        risk_quantity = self.calculate_risk_based(price, stop_loss_percent)
        
        # Method 2: Fixed percentage sizing
        fixed_quantity = self.calculate_fixed_quantity(price)
        
        # Use minimum of both methods
        quantity = min(risk_quantity, fixed_quantity)
        
        # If volatility provided, potentially reduce
        if atr_percent and atr_percent > 3.0:
            # High volatility - reduce by 50%
            quantity = int(quantity * 0.5)
            
        return quantity
    
    def get_max_quantity(self, price: float) -> int:
        """Get absolute maximum quantity allowed"""
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        max_position_value = available_capital * (self.config.MAX_POSITION_SIZE_PERCENT / 100)
        
        return int(max_position_value / price)
    
    def validate_quantity(self, quantity: int, price: float) -> tuple[bool, str]:
        """
        Validate calculated quantity
        
        Args:
            quantity: Quantity to validate
            price: Price per unit
            
        Returns:
            (is_valid, message)
        """
        portfolio = self.broker.get_portfolio()
        available_capital = portfolio.available_cash
        
        position_value = quantity * price
        
        # Check against available capital
        if position_value > available_capital:
            return False, f"Insufficient capital: {position_value:.2f} > {available_capital:.2f}"
        
        # Check against max position limit
        max_position = available_capital * (self.config.MAX_POSITION_SIZE_PERCENT / 100)
        if position_value > max_position:
            return False, f"Exceeds max position: {position_value:.2f} > {max_position:.2f}"
        
        # Check minimum order value
        if position_value < self.config.MIN_ORDER_VALUE:
            return False, f"Below minimum order: {position_value:.2f} < {self.config.MIN_ORDER_VALUE}"
        
        return True, "OK"
