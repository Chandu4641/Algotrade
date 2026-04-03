"""
Signal Generator
================
Processes market data and generates trade signals
SEBI 2026: Uses real API data with rate limiting
"""

import logging
import time
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from enum import Enum
import sys
from pathlib import Path

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from brokers.base import BaseBroker, Quote
    from trading.engine import TradeSignal
    from trading.strategy import get_strategy, APIRateLimiter
else:
    from ..brokers.base import BaseBroker, Quote
    from .engine import TradeSignal
    from .strategy import get_strategy, APIRateLimiter


"""
Signal Generator
================
Processes market data and generates trade signals
SEBI 2026: Uses real API data with rate limiting
Top-Down selection: Filter top Pharma stocks by fundamentals
"""

import logging
import time
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from enum import Enum
import sys
import requests
from pathlib import Path

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from brokers.base import BaseBroker, Quote
    from trading.engine import TradeSignal
    from trading.strategy import get_strategy, APIRateLimiter
else:
    from ..brokers.base import BaseBroker, Quote
    from .engine import TradeSignal
    from .strategy import get_strategy, APIRateLimiter


# Top-Down Pharma Stock Selection Criteria
PHARMA_FILTER_CRITERIA = {
    "min_net_profit_margin": 15.0,  # > 15% Net Profit Margin
    "max_debt_to_equity": 0.5,       # < 0.5 Debt-to-Equity
    "min_market_cap": 10000,         # Crores (optional)
}

# Default Pharma stocks (will be filtered by fundamentals)
PHARMA_SECTOR_STOCKS = [
    "SUNPHARMA",  # Sun Pharmaceutical
    "DIVISLAB",   # Divi's Laboratories
    "CIPLA",      # Cipla
    "DRREDDY",    # Dr. Reddy's
    "TORNTPHARM", # Torrent Pharma
    "APLLTD",     # Aurobindo Pharma
    "GLENMARK",   # Glenmark
    "LUPIN",      # Lupin
    "ALKEM",      # Alkem Labs
    "AUROPHARMA", # Aurobindo Pharma
    "MANKIND",    # Mankind Pharma
    "GLAXOSMITH", # GlaxoSmithKline
]


class TopDownSelector:
    """
    Top-Down stock selection for Pharma sector
    Filters stocks based on fundamental criteria
    """
    
    def __init__(self, api_key: str = None):
        self.api_key = api_key
        self.logger = logging.getLogger("TopDownSelector")
        self._cached_fundamentals = {}
    
    def get_pharma_stocks_by_fundamentals(self) -> List[Dict]:
        """
        Get filtered Pharma stocks based on criteria
        Net Profit Margin > 15% and Debt-to-Equity < 0.5
        
        Returns:
            List of filtered stocks with fundamentals
        """
        # In production, fetch from screener API (tickertape, screener.in, etc.)
        # For now, return pre-defined list with mock fundamentals
        filtered_stocks = []
        
        # Mock fundamental data (in production, fetch from API)
        stock_fundamentals = {
            "SUNPHARMA": {"net_profit_margin": 18.5, "debt_to_equity": 0.25, "market_cap": 250000},
            "DIVISLAB": {"net_profit_margin": 22.0, "debt_to_equity": 0.15, "market_cap": 85000},
            "CIPLA": {"net_profit_margin": 16.5, "debt_to_equity": 0.35, "market_cap": 75000},
            "DRREDDY": {"net_profit_margin": 20.0, "debt_to_equity": 0.40, "market_cap": 65000},
            "TORNTPHARM": {"net_profit_margin": 17.0, "debt_to_equity": 0.45, "market_cap": 55000},
            "APLLTD": {"net_profit_margin": 14.0, "debt_to_equity": 0.55, "market_cap": 45000},  # Doesn't meet criteria
            "GLENMARK": {"net_profit_margin": 12.0, "debt_to_equity": 0.60, "market_cap": 35000},  # Doesn't meet criteria
            "LUPIN": {"net_profit_margin": 11.0, "debt_to_equity": 0.70, "market_cap": 40000},  # Doesn't meet criteria
            "ALKEM": {"net_profit_margin": 19.0, "debt_to_equity": 0.30, "market_cap": 52000},
            "MANKIND": {"net_profit_margin": 21.0, "debt_to_equity": 0.20, "market_cap": 48000},
        }
        
        min_margin = PHARMA_FILTER_CRITERIA["min_net_profit_margin"]
        max_de = PHARMA_FILTER_CRITERIA["max_debt_to_equity"]
        
        for symbol, fundamentals in stock_fundamentals.items():
            if (fundamentals["net_profit_margin"] > min_margin and 
                fundamentals["debt_to_equity"] < max_de):
                filtered_stocks.append({
                    "symbol": symbol,
                    "net_profit_margin": fundamentals["net_profit_margin"],
                    "debt_to_equity": fundamentals["debt_to_equity"],
                    "market_cap": fundamentals["market_cap"],
                    "score": fundamentals["net_profit_margin"] - (fundamentals["debt_to_equity"] * 10)
                })
        
        # Sort by score (higher is better)
        filtered_stocks.sort(key=lambda x: x["score"], reverse=True)
        
        # Take top 5
        top_5 = filtered_stocks[:5]
        
        self.logger.info(f"Top-Down filtered: {len(top_5)} Pharma stocks meeting criteria")
        for stock in top_5:
            self.logger.info(f"  {stock['symbol']}: Margin={stock['net_profit_margin']}%, D/E={stock['debt_to_equity']}")
        
        return top_5
    
    def get_top_n_symbols(self, n: int = 5) -> List[str]:
        """Get top N symbols based on fundamentals"""
        filtered = self.get_pharma_stocks_by_fundamentals()
        return [s["symbol"] for s in filtered[:n]]


class SignalStrength(Enum):
    """Signal strength levels"""
    WEAK = 1
    MODERATE = 2
    STRONG = 3
    VERY_STRONG = 4


class SignalGenerator:
    """
    Generates trading signals based on multiple strategies
    and market conditions
    Uses real API data with SEBI 2026 rate limiting
    """
    
    # Global rate limiter for signal generation
    _signal_limiter = APIRateLimiter(max_calls=10, time_window=1.0)
    
    def __init__(self, broker: BaseBroker, config: dict = None):
        self.broker = broker
        self.config = config or {}
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # Rate limiter for API calls
        self.rate_limiter = self._signal_limiter
        
        # Top-Down selector for Pharma stocks
        self.top_down_selector = TopDownSelector()
    
    def fetch_pharma_sector_data(self, days: int = 20, use_top_down: bool = True) -> Dict[str, List[Dict]]:
        """
        Fetch historical data for Pharma sector stocks
        Uses real API calls with rate limiting
        Top-Down: Filters top 5 stocks by fundamentals first
        
        Args:
            days: Number of days of historical data
            use_top_down: Use fundamental filtering
            
        Returns:
            Dictionary mapping symbol to candle data
        """
        # Top-Down selection: Get top 5 stocks by fundamentals
        if use_top_down:
            top_stocks = self.top_down_selector.get_top_n_symbols(5)
            self.logger.info(f"Top-Down selection: Using top 5 Pharma stocks: {top_stocks}")
            symbols_to_fetch = top_stocks
        else:
            symbols_to_fetch = PHARMA_SECTOR_STOCKS
        
        self.logger.info(f"Fetching Pharma sector data for {len(symbols_to_fetch)} stocks...")
        
        sector_data = {}
        
        for symbol in symbols_to_fetch:
            # Rate limit to prevent API blocking (SEBI 2026: max 10 OPS)
            self.rate_limiter.wait_and_acquire()
            
            try:
                if hasattr(self.broker, 'get_historical_candles'):
                    to_date = datetime.now()
                    from_date = to_date - timedelta(days=days)
                    
                    # Fetch last 100 5-minute candles
                    candles = self.broker.get_historical_candles(
                        symbol=symbol,
                        exchange="NSE",
                        from_date=from_date,
                        to_date=to_date,
                        interval="5minute"
                    )
                    
                    if candles:
                        # Limit to last 100 candles
                        candles = candles[-100:] if len(candles) > 100 else candles
                        sector_data[symbol] = candles
                        self.logger.debug(f"Fetched {len(candles)} candles for {symbol}")
                    else:
                        self.logger.warning(f"No data returned for {symbol}")
                else:
                    self.logger.warning(f"Broker does not support get_historical_candles")
                    
            except Exception as e:
                self.logger.error(f"Error fetching data for {symbol}: {e}")
                # Continue with next stock
        
        self.logger.info(f"Successfully fetched data for {len(sector_data)} Pharma stocks")
        return sector_data
    
    def analyze_pharma_sector(self, strategy_name: str = "momentum") -> List[Dict]:
        """
        Analyze Pharma sector stocks with real data
        
        Args:
            strategy_name: Strategy to use (momentum, breakout, mean_reversion)
            
        Returns:
            List of signals sorted by confidence
        """
        # Fetch real data
        sector_data = self.fetch_pharma_sector_data(days=20)
        
        if not sector_data:
            self.logger.warning("No sector data fetched")
            return []
        
        # Get strategy
        strategy = get_strategy(strategy_name, self.broker)
        
        signals = []
        
        for symbol, candles in sector_data.items():
            # Convert candles to quotes for strategy
            quotes = []
            for candle in candles:
                quote = Quote(
                    symbol=symbol,
                    exchange="NSE",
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
            
            # Analyze with strategy
            if strategy_name == "momentum":
                analysis = self._analyze_momentum(quotes, symbol)
            elif strategy_name == "breakout":
                analysis = self._analyze_breakout(quotes, symbol)
            else:
                analysis = self._analyze_momentum(quotes, symbol)
            
            if analysis and analysis.get("confidence", 0) > 0:
                signals.append(analysis)
        
        # Sort by confidence
        signals.sort(key=lambda x: x.get("confidence", 0), reverse=True)
        
        return signals
    
    def _analyze_momentum(self, quotes: List[Quote], symbol: str) -> Dict:
        """Analyze with Momentum strategy using real data"""
        if not quotes or len(quotes) < 20:
            return {"symbol": symbol, "signal": "HOLD", "confidence": 0}
        
        prices = [q.last_price for q in quotes]
        
        # Calculate RSI
        rsi = self._calculate_rsi(prices)
        
        # Calculate SMAs
        sma_20 = self._calculate_sma(prices, 20)
        sma_50 = self._calculate_sma(prices, 50) if len(prices) >= 50 else None
        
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
            "symbol": symbol,
            "exchange": "NSE",
            "signal": signal,
            "confidence": confidence,
            "reasons": reasons,
            "indicators": {
                "rsi": rsi,
                "sma_20": sma_20,
                "sma_50": sma_50
            }
        }
    
    def _analyze_breakout(self, quotes: List[Quote], symbol: str) -> Dict:
        """Analyze with Breakout strategy using real data"""
        if not quotes or len(quotes) < 20:
            return {"symbol": symbol, "signal": "HOLD", "confidence": 0}
        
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
        if current > high_20 * 0.98:
            signal = "BUY"
            confidence = 60
            reasons.append(f"Near 20-day high: {current:.2f}")
        
        if current < low_20 * 1.02:
            if signal == "HOLD":
                signal = "SELL"
                confidence = 60
            reasons.append(f"Near 20-day low: {current:.2f}")
        
        # Narrow range consolidation
        if range_pct < 3:
            confidence += 10
            reasons.append(f"Narrow consolidation: {range_pct:.2f}%")
        
        return {
            "symbol": symbol,
            "exchange": "NSE",
            "signal": signal,
            "confidence": confidence,
            "reasons": reasons,
            "indicators": {
                "high_20": high_20,
                "low_20": low_20,
                "range_pct": range_pct
            }
        }
    
    def _calculate_sma(self, prices: List[float], period: int) -> Optional[float]:
        """Calculate Simple Moving Average"""
        if len(prices) < period:
            return None
        return sum(prices[-period:]) / period
    
    def _calculate_rsi(self, prices: List[float], period: int = 14) -> Optional[float]:
        """Calculate RSI"""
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
    
    # ============================================
    # Legacy SignalGenerator methods for backward compatibility
    # ============================================
    
    def check_market_hours(self) -> tuple[bool, str]:
        """
        Check if market is open for trading
        
        Returns:
            (is_open, status_message)
        """
        now = datetime.now()
        current_time = now.time()
        
        # Market hours (IST)
        market_open = datetime.strptime("09:15", "%H:%M").time()
        market_close = datetime.strptime("15:30", "%H:%M").time()
        
        # Check if weekday
        if now.weekday() >= 5:
            return False, "Market closed (Weekend)"
        
        # Check time
        if current_time < market_open:
            return False, "Market not open yet"
        elif current_time >= market_close:
            return False, "Market closed"
        else:
            return True, "Market open"
    
    def check_circuit_limits(self, symbol: str, exchange: str) -> bool:
        """
        Check if symbol is within circuit limits
        
        Args:
            symbol: Trading symbol
            exchange: Exchange
            
        Returns:
            True if can trade (not in circuit)
        """
        quote = self.broker.get_quote(symbol, exchange)
        if not quote:
            return True  # Allow trading if can't get quote
            
        # Check for circuit breaker triggered
        # This is simplified - in real implementation, check with exchange data
        return True
    
    def calculate_signal_strength(self, indicators: Dict) -> SignalStrength:
        """
        Calculate signal strength from indicators
        
        Args:
            indicators: Dictionary of indicator values
            
        Returns:
            SignalStrength enum
        """
        score = 0
        
        # RSI
        rsi = indicators.get("rsi")
        if rsi:
            if rsi < 30 or rsi > 70:
                score += 2
            elif rsi < 40 or rsi > 60:
                score += 1
        
        # Moving averages
        sma_20 = indicators.get("sma_20")
        sma_50 = indicators.get("sma_50")
        current = indicators.get("current_price")
        
        if sma_20 and current:
            if current > sma_20:
                score += 1
            else:
                score -= 1
                
        if sma_20 and sma_50:
            if sma_20 > sma_50:
                score += 1
            else:
                score -= 1
        
        # Bollinger bands
        bollinger = indicators.get("bollinger")
        if bollinger:
            if current < bollinger.get("lower") or current > bollinger.get("upper"):
                score += 2
        
        # Convert score to strength
        if score >= 4:
            return SignalStrength.VERY_STRONG
        elif score >= 2:
            return SignalStrength.STRONG
        elif score >= 0:
            return SignalStrength.MODERATE
        else:
            return SignalStrength.WEAK
    
    def filter_signals(self, signals: List[Dict], 
                       min_confidence: int = 50) -> List[Dict]:
        """
        Filter signals based on confidence and market conditions
        
        Args:
            signals: List of signal dictionaries
            min_confidence: Minimum confidence threshold
            
        Returns:
            Filtered signals
        """
        filtered = []
        
        for signal in signals:
            # Check confidence
            if signal.get("confidence", 0) < min_confidence:
                continue
                
            # Check circuit limits
            symbol = signal.get("symbol")
            exchange = signal.get("exchange", "NSE")
            
            if not self.check_circuit_limits(symbol, exchange):
                self.logger.warning(f"{symbol} in circuit limit - skipping")
                continue
                
            filtered.append(signal)
        
        return filtered
    
    def rank_signals(self, signals: List[Dict]) -> List[Dict]:
        """
        Rank signals by various factors
        
        Args:
            signals: List of signal dictionaries
            
        Returns:
            Ranked signals
        """
        ranked = []
        
        for signal in signals:
            score = signal.get("confidence", 0)
            
            # Add bonus for strong indicators
            indicators = signal.get("indicators", {})
            
            # Volume bonus
            quote = self.broker.get_quote(signal["symbol"], signal["exchange"])
            if quote and quote.volume > 1000000:
                score += 10
            
            # Add to ranked list
            signal["rank_score"] = score
            ranked.append(signal)
        
        # Sort by rank score
        ranked.sort(key=lambda x: x["rank_score"], reverse=True)
        
        return ranked
    
    def get_best_signal(self, symbols: List[str], exchange: str = "NSE",
                       strategy_name: str = "momentum") -> Optional[Dict]:
        """
        Get the best trading signal from a list of symbols
        
        Args:
            symbols: List of symbols to scan
            exchange: Exchange to trade on
            strategy_name: Strategy to use
            
        Returns:
            Best signal dictionary or None
        """
        # Import here to avoid circular dependency
        from .strategy import get_strategy
        
        # Get strategy
        strategy = get_strategy(strategy_name, self.broker)
        
        # Scan symbols
        signals = strategy.scan_symbols(symbols, exchange)
        
        if not signals:
            return None
        
        # Filter signals
        filtered = self.filter_signals(signals)
        
        if not filtered:
            return None
        
        # Rank signals
        ranked = self.rank_signals(filtered)
        
        return ranked[0] if ranked else None
    
    def should_exit_trade(self, symbol: str, exchange: str,
                          entry_price: float, is_long: bool) -> tuple[bool, str]:
        """
        Determine if a trade should be exited
        
        Args:
            symbol: Trading symbol
            exchange: Exchange
            entry_price: Entry price
            is_long: Whether trade is long
            
        Returns:
            (should_exit, reason)
        """
        quote = self.broker.get_quote(symbol, exchange)
        if not quote:
            return False, ""
        
        current_price = quote.last_price
        
        # Calculate stop loss and target percentages
        # These would typically come from the trade configuration
        stop_loss_pct = 1.0  # 1%
        target_pct = 2.0  # 2%
        
        if is_long:
            # Check stop loss
            if current_price <= entry_price * (1 - stop_loss_pct / 100):
                return True, "STOP_LOSS"
            
            # Check target
            if current_price >= entry_price * (1 + target_pct / 100):
                return True, "TARGET"
        else:
            # Short trade
            if current_price >= entry_price * (1 + stop_loss_pct / 100):
                return True, "STOP_LOSS"
            
            if current_price <= entry_price * (1 - target_pct / 100):
                return True, "TARGET"
        
        return False, ""
    
    def generate_daily_signals(self, stocks: List[str], 
                               derivatives: List[str]) -> Dict[str, List[Dict]]:
        """
        Generate signals for all trading instruments
        
        Args:
            stocks: List of stock symbols
            derivatives: List of derivative symbols
            
        Returns:
            Dictionary with stock_signals and derivative_signals
        """
        from .strategy import get_strategy
        
        results = {
            "stock_signals": [],
            "derivative_signals": [],
            "timestamp": datetime.now()
        }
        
        # Strategy
        strategy = get_strategy("momentum", self.broker)
        
        # Scan stocks
        self.logger.info("Scanning stocks for signals...")
        stock_signals = strategy.scan_symbols(stocks, "NSE")
        results["stock_signals"] = self.filter_signals(stock_signals)
        
        # Scan derivatives (NFO)
        self.logger.info("Scanning derivatives for signals...")
        derivative_signals = strategy.scan_symbols(derivatives, "NFO")
        results["derivative_signals"] = self.filter_signals(derivative_signals)
        
        # Rank signals
        results["stock_signals"] = self.rank_signals(results["stock_signals"])
        results["derivative_signals"] = self.rank_signals(results["derivative_signals"])
        
        return results
