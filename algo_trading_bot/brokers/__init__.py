"""
Broker Connectors for Algo Trading Bot
=======================================
Supports Zerodha Kite, Upstox, and Alice Blue APIs
"""

from .base import BaseBroker
from .zerodha import ZerodhaBroker
from .upstox import UpstoxBroker
from .alice_blue import AliceBlueBroker

__all__ = [
    "BaseBroker",
    "ZerodhaBroker", 
    "UpstoxBroker",
    "AliceBlueBroker",
    "get_broker"
]


def get_broker(broker_name: str, config: dict) -> BaseBroker:
    """
    Factory function to get broker instance
    
    Args:
        broker_name: Name of the broker (zerodha, upstox, alice_blue)
        config: Configuration dictionary for the broker
        
    Returns:
        BaseBroker instance
    """
    broker_name = broker_name.lower()
    
    if broker_name == "zerodha":
        return ZerodhaBroker(config)
    elif broker_name == "upstox":
        return UpstoxBroker(config)
    elif broker_name == "alice_blue":
        return AliceBlueBroker(config)
    else:
        raise ValueError(f"Unsupported broker: {broker_name}")
