"""
Trading Engine for Algo Trading Bot
====================================
Core trading logic with strategy implementation
"""

import sys
from pathlib import Path

# Handle imports
if __name__ == "__main__" or "." not in __package__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from trading.engine import TradingEngine
    from trading.strategy import TradingStrategy
    from trading.signals import SignalGenerator
    from trading.ml_models import PricePredictor, HybridSignalGenerator
else:
    from .engine import TradingEngine
    from .strategy import TradingStrategy
    from .signals import SignalGenerator
    from .ml_models import PricePredictor, HybridSignalGenerator

__all__ = [
    "TradingEngine",
    "TradingStrategy", 
    "SignalGenerator",
    "PricePredictor",
    "HybridSignalGenerator"
]
