"""
Trading Strategy Module
=======================
Strategy implementation for generating trading signals
SEBI 2026: Includes rate limiting for API calls
"""

import logging
import time
import threading
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import statistics
import sys
from pathlib import Path

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from brokers.base import BaseBroker, Quote
else:
    from ..brokers.base import BaseBroker, Quote


class APIRateLimiter:
    """
    SEBI 2026: Rate limiter to prevent API blocking
    Ensures max 10 orders per second (can be adjusted for API calls)
    """
    
    def __init__(self, max_calls: int = 10, time_window: float = 1.0):
        self.max_calls = max_calls
        self.time_window = time_window
        self._calls = []
        self._lock = threading.Lock()
        self.logger = logging.getLogger("RateLimiter")
    
    def wait_and_acquire(self):
        """Wait until a call can be made, then acquire slot"""
        with self._lock:
            now = time.time()
            
            # Remove old calls outside time window
            while self._calls and now - self._calls[0] > self.time_window:
                self._calls.pop(0)
            
            # If at limit, wait
            if len(self._calls) >= self.max_calls:
                wait_time = self.time_window - (now - self._calls[0])
                if wait_time > 0:
                    self.logger.debug(f"Rate limit: waiting {wait_time:.2f}s")
                    time.sleep(wait_time)
                    now = time.time()
                    # Clean again after wait
                    while self._calls and now - self._calls[0] > self.time_window:
                        self._calls.pop(0)
            
            # Acquire slot
            self._calls.append(now)
    
    def acquire(self):
        """Try to acquire a slot without waiting"""
        with self._lock:
            now = time.time()
            
            # Remove old calls
            while self._calls and now - self._calls[0] > self.time_window:
                self._calls.pop(0)
            
            if len(self._calls) < self.max_calls:
                self._calls.append(now)
                return True
            
            return False


# Global rate limiter for API calls
_api_limiter = APIRateLimiter(max_calls=10, time_window=1.0)


@dataclass
class IndicatorData:
    """Technical indicator data"""
    name: str
    value: float
    signal: str  # BULLISH, BEARISH, NEUTRAL


class TradingStrategy:
    """
    Base trading strategy with technical indicators
    """
    
    def __init__(self, broker: BaseBroker, config: dict = None):
        self.broker = broker
        self.config = config or {}
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # Rate limiter for API calls
        self.rate_limiter = _api_limiter
    
    def get_historical_data(self, symbol: str, exchange: str,
                            days: int = 20) -> List[Quote]:
        """
        Get historical data for analysis using real API calls
        
        Args:
            symbol: Trading symbol
            exchange: Exchange
            days: Number of days
            
        Returns:
            List of quotes
        """
        # Use rate limiter to prevent API blocking
        self.rate_limiter.wait_and_acquire()
        
        # Check if broker has get_historical_candles method
        if hasattr(self.broker, 'get_historical_candles'):
            try:
                # Get last 100 candles with 5-minute interval
                to_date = datetime.now()
                from_date = to_date - timedelta(days=days)
                
                candles = self.broker.get_historical_candles(
                    symbol=symbol,
                    exchange=exchange,
                    from_date=from_date,
                    to_date=to_date,
                    interval="5minute"
                )
                
                if candles:
                    # Convert candles to Quote objects
                    quotes = []
                    for candle in candles:
                        quote = Quote(
                            symbol=symbol,
                            exchange=exchange,
                            last_price=candle.get("close", 0),
                            open=candle.get("open", 0),
                            high=candle.get("high", 0),
                            low=candle.get("low", 0),
                            close=candle.get("close", 0),
                            volume=candle.get("volume", 0),
                            bid=0,
                            ask=0
                        )
                        quotes.append(quote)
                    
                    self.logger.debug(f"Fetched {len(quotes)} candles for {symbol}")
                    return quotes
                    
            except Exception as e:
                self.logger.error(f"Error fetching historical data for {symbol}: {e}")
        
        # Fallback: get current quote
        current = self.broker.get_quote(symbol, exchange)
        if current:
            return [current]
        
        return []
    
    def calculate_sma(self, prices: List[float], period: int) -> Optional[float]:
        """Calculate Simple Moving Average"""
        if len(prices) < period:
            return None
        return sum(prices[-period:]) / period
    
    def calculate_ema(self, prices: List[float], period: int) -> Optional[float]:
        """Calculate Exponential Moving Average"""
        if len(prices) < period:
            return None
            
        multiplier = 2 / (period + 1)
        ema = prices[0]
        
        for price in prices[1:]:
            ema = (price * multiplier) + (ema * (1 - multiplier))
            
        return ema
    
    def calculate_rsi(self, prices: List[float], period: int = 14) -> Optional[float]:
        """Calculate Relative Strength Index"""
        if len(prices) < period + 1:
            return None
            
        gains = []
        losses = []
        
        for i in range(1, len(prices)):
            change = prices[i] - prices[i-1]
            if change > 0:
                gains.append(change)
                losses.append(0)
            else:
                gains.append(0)
                losses.append(abs(change))
        
        if len(gains) < period:
            return None
            
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period
        
        if avg_loss == 0:
            return 100
            
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def calculate_atr(self, quotes: List[Quote], period: int = 14) -> Optional[float]:
        """Calculate Average True Range"""
        if len(quotes) < period + 1:
            return None
            
        true_ranges = []
        
        for i in range(1, len(quotes)):
            high = quotes[i].high
            low = quotes[i].low
            prev_close = quotes[i-1].close
            
            tr = max(
                high - low,
                abs(high - prev_close),
                abs(low - prev_close)
            )
            true_ranges.append(tr)
        
        if len(true_ranges) < period:
            return None
            
        return sum(true_ranges[-period:]) / period
    
    def calculate_bollinger_bands(self, prices: List[float], 
                                  period: int = 20, 
                                  std_dev: int = 2) -> Optional[Dict[str, float]]:
        """Calculate Bollinger Bands"""
        if len(prices) < period:
            return None
            
        sma = self.calculate_sma(prices, period)
        if sma is None:
            return None
            
        recent_prices = prices[-period:]
        variance = sum((x - sma) ** 2 for x in recent_prices) / period
        std = variance ** 0.5
        
        return {
            "upper": sma + (std_dev * std),
            "middle": sma,
            "lower": sma - (std_dev * std)
        }


class MomentumStrategy(TradingStrategy):
    """
    Momentum-based trading strategy
    Uses RSI, MACD, and moving averages
    """
    
    def __init__(self, broker: BaseBroker, config: dict = None):
        super().__init__(broker, config)
        self.name = "momentum"
        
    def analyze(self, symbol: str, exchange: str = "NSE") -> Dict:
        """
        Analyze symbol and return signals
        
        Returns:
            Dictionary with analysis results
        """
        quotes = self.get_historical_data(symbol, exchange)
        
        if not quotes:
            return {"signal": "HOLD", "confidence": 0}
            
        prices = [q.last_price for q in quotes]
        
        # Calculate indicators
        rsi = self.calculate_rsi(prices)
        sma_20 = self.calculate_sma(prices, 20)
        sma_50 = self.calculate_sma(prices, 50) if len(prices) >= 50 else None
        
        # Generate signal
        signal = "HOLD"
        confidence = 0
        reasons = []
        
        # RSI-based signals
        if rsi:
            if rsi < 30:
                signal = "BUY"
                confidence = 70
                reasons.append(f"RSI oversold: {rsi:.2f}")
            elif rsi > 70:
                signal = "SELL"
                confidence = 70
                reasons.append(f"RSI overbought: {rsi:.2f}")
        
        # Moving average confirmation
        if sma_20 and prices[-1] > sma_20:
            if signal == "BUY":
                confidence += 15
                reasons.append("Price above SMA20")
            elif signal == "HOLD":
                signal = "BUY"
                confidence = 50
                reasons.append("Price above SMA20")
                
        if sma_20 and sma_50:
            if sma_20 > sma_50:
                if signal == "BUY":
                    confidence += 10
                    reasons.append("Golden cross (SMA20 > SMA50)")
        
        return {
            "signal": signal,
            "confidence": confidence,
            "reasons": reasons,
            "indicators": {
                "rsi": rsi,
                "sma_20": sma_20,
                "sma_50": sma_50
            }
        }
    
    def scan_symbols(self, symbols: List[str], exchange: str = "NSE") -> List[Dict]:
        """
        Scan multiple symbols for trading opportunities
        
        Returns:
            List of analysis results sorted by confidence
        """
        signals = []
        
        for symbol in symbols:
            analysis = self.analyze(symbol, exchange)
            if analysis["confidence"] > 0:
                analysis["symbol"] = symbol
                analysis["exchange"] = exchange
                signals.append(analysis)
        
        # Sort by confidence
        signals.sort(key=lambda x: x["confidence"], reverse=True)
        
        return signals


class BreakoutStrategy(TradingStrategy):
    """
    Breakout trading strategy
    Identifies price breakouts from consolidation
    """
    
    def __init__(self, broker: BaseBroker, config: dict = None):
        super().__init__(broker, config)
        self.name = "breakout"
        
    def analyze(self, symbol: str, exchange: str = "NSE") -> Dict:
        """Analyze for breakout opportunities"""
        quotes = self.get_historical_data(symbol, exchange)
        
        if not quotes or len(quotes) < 20:
            return {"signal": "HOLD", "confidence": 0}
            
        prices = [q.last_price for q in quotes]
        
        # Calculate high/low range
        high_20 = max(prices[-20:])
        low_20 = min(prices[-20:])
        current = prices[-1]
        
        range_pct = ((high_20 - low_20) / low_20) * 100 if low_20 > 0 else 0
        
        signal = "HOLD"
        confidence = 0
        reasons = []
        
        # Breakout detection
        if current > high_20 * 0.98:  # Near 20-day high
            signal = "BUY"
            confidence = 60
            reasons.append(f"Near 20-day high: {current:.2f}")
            
        if current < low_20 * 1.02:  # Near 20-day low
            if signal == "HOLD":
                signal = "SELL"
                confidence = 60
            reasons.append(f"Near 20-day low: {current:.2f}")
        
        # Narrow range consolidation
        if range_pct < 3:
            confidence += 10
            reasons.append(f"Narrow consolidation: {range_pct:.2f}%")
        
        return {
            "signal": signal,
            "confidence": confidence,
            "reasons": reasons,
            "indicators": {
                "high_20": high_20,
                "low_20": low_20,
                "range_pct": range_pct
            }
        }


class MeanReversionStrategy(TradingStrategy):
    """
    Mean reversion strategy
    Trades based on price returning to average
    """
    
    def __init__(self, broker: BaseBroker, config: dict = None):
        super().__init__(broker, config)
        self.name = "mean_reversion"
        
    def analyze(self, symbol: str, exchange: str = "NSE") -> Dict:
        """Analyze for mean reversion opportunities"""
        quotes = self.get_historical_data(symbol, exchange)
        
        if not quotes or len(quotes) < 20:
            return {"signal": "HOLD", "confidence": 0}
            
        prices = [q.last_price for q in quotes]
        
        sma = self.calculate_sma(prices, 20)
        bollinger = self.calculate_bollinger_bands(prices)
        
        current = prices[-1]
        
        signal = "HOLD"
        confidence = 0
        reasons = []
        
        if sma and bollinger:
            # Price below lower band = oversold = buy
            if current < bollinger["lower"]:
                signal = "BUY"
                confidence = 70
                reasons.append("Price below lower Bollinger Band")
            
            # Price above upper band = overbought = sell
            elif current > bollinger["upper"]:
                signal = "SELL"
                confidence = 70
                reasons.append("Price above upper Bollinger Band")
            
            # Price significantly below SMA
            elif current < sma * 0.97:
                signal = "BUY"
                confidence = 50
                reasons.append("Price significantly below SMA")
        
        return {
            "signal": signal,
            "confidence": confidence,
            "reasons": reasons,
            "indicators": {
                "sma": sma,
                "bollinger": bollinger
            }
        }


def get_strategy(strategy_name: str, broker: BaseBroker) -> TradingStrategy:
    """
    Factory function to get strategy instance
    
    Args:
        strategy_name: Name of the strategy
        broker: Broker instance
        
    Returns:
        TradingStrategy instance
    """
    strategies = {
        "momentum": MomentumStrategy,
        "breakout": BreakoutStrategy,
        "mean_reversion": MeanReversionStrategy
    }
    
    strategy_class = strategies.get(strategy_name.lower())
    if strategy_class:
        return strategy_class(broker)
    else:
        # Default to momentum
        return MomentumStrategy(broker)
