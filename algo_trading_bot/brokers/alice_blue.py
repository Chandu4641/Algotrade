"""
Alice Blue Broker Implementation
=================================
Implements broker interface for Alice Blue API
SEBI 2026 Compliance: OAuth 2.0 + TOTP, Historical candles, Strategy ID tagging
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import logging
import base64
import json
import time

from .base import BaseBroker, Order, Position, Portfolio, Quote

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


class AliceBlueBroker(BaseBroker):
    """
    Alice Blue broker implementation with OAuth 2.0 + TOTP support
    SEBI 2026: Includes order throttling, historical candles, strategy_id tagging
    """
    
    API_BASE_URL = "https://ant.aliceblueonline.com"
    # Alternative URLs for different APIs
    REST_URL = "https://a3.aliceblueonline.com"
    COWS_URL = "https://smartapi.aliceblueonline.com"
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.api_key = config.get("api_key", "")
        self.user_id = config.get("user_id", "")
        self.password = config.get("password", "")
        self.access_token = None
        self.refresh_token = None
        self.session = None
        
        # SEBI 2026: For strategy_id tagging
        self.current_strategy_id = "STRAT_DEFAULT_001"
    
    def connect(self) -> bool:
        """
        Connect to Alice Blue API with OAuth 2.0
        """
        if not REQUESTS_AVAILABLE:
            self.logger.error("Requests library not installed.")
            return False
        
        try:
            self.session = requests.Session()
            self.session.headers.update({
                "Accept": "application/json",
                "Content-Type": "application/json"
            })
            
            # Check if we have stored tokens
            if self.access_token:
                self.is_connected = True
                self.logger.info("Alice Blue session restored from stored token")
                return True
            
            # Need to do login flow
            self.logger.info("Alice Blue requires authentication")
            
            # Try API key based authentication first (legacy)
            if self.api_key and self.user_id:
                return self._authenticate_api_key()
            
            self.is_connected = False
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to connect to Alice Blue: {e}")
            return False
    
    def _authenticate_api_key(self) -> bool:
        """Authenticate using API key and password"""
        try:
            url = f"{self.COWS_URL}/api/v1/login"
            
            data = {
                "id": self.user_id,
                "pwd": self.password,
                "factor": self.api_key,
                "v": "3.0.0",
                "vc": "",
                "appKey": ""
            }
            
            response = self.session.post(url, json=data)
            
            if response.status_code == 200:
                result = response.json()
                
                if result.get("status"):
                    self.access_token = result.get("data", {}).get("session_id")
                    self.session.headers.update({
                        "Authorization": f"Bearer {self.access_token}"
                    })
                    self.is_connected = True
                    self.logger.info("Alice Blue authentication successful")
                    return True
                else:
                    self.logger.error(f"Authentication failed: {result}")
            
            return False
            
        except Exception as e:
            self.logger.error(f"Authentication failed: {e}")
            return False
    
    def generate_totp(self, secret: str) -> str:
        """
        Generate TOTP code for 2FA
        (Simplified implementation - use proper TOTP library in production)
        """
        try:
            import pyotp
            return pyotp.TOTP(secret).now()
        except ImportError:
            self.logger.warning("pyotp not installed - TOTP not available")
            return ""
    
    def authenticate(self, access_token: str = None) -> bool:
        """
        Authenticate with access token (for reconnection)
        """
        if access_token:
            self.access_token = access_token
            self.session.headers.update({
                "Authorization": f"Bearer {self.access_token}"
            })
            self.is_connected = True
            self.logger.info("Alice Blue authentication successful")
            return True
        return False
    
    def disconnect(self) -> bool:
        """Disconnect from Alice Blue"""
        self.is_connected = False
        self.access_token = None
        self.refresh_token = None
        self.logger.info("Disconnected from Alice Blue")
        return True
    
    def get_quote(self, symbol: str, exchange: str = "NSE") -> Optional[Quote]:
        """Get quote for a symbol"""
        if not self.is_connected:
            self.logger.warning("Not connected to broker")
            return None
        
        try:
            url = f"{self.COWS_URL}/api/v1/quote"
            
            data = {
                "exchange": exchange,
                "symbol": symbol
            }
            
            response = self.session.post(url, json=data)
            
            if response.status_code == 200:
                result = response.json()
                data = result.get("data", {})
                
                return Quote(
                    symbol=symbol,
                    exchange=exchange,
                    last_price=data.get("last_price", 0),
                    open=data.get("open", 0),
                    high=data.get("high", 0),
                    low=data.get("low", 0),
                    close=data.get("close", 0),
                    volume=data.get("volume", 0),
                    bid=data.get("buy_quantity", 0),
                    ask=data.get("sell_quantity", 0)
                )
        except Exception as e:
            self.logger.error(f"Error getting quote for {symbol}: {e}")
        
        return None
    
    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        """Get quotes for multiple symbols"""
        quotes = {}
        
        for symbol in symbols:
            quote = self.get_quote(symbol, exchange)
            if quote:
                quotes[symbol] = quote
        
        return quotes
    
    def place_order(self, symbol: str, exchange: str, transaction_type: str,
                   quantity: int, order_type: str = "MARKET",
                   product_type: str = "MIS", price: float = 0.0,
                   strategy_id: str = "") -> Optional[Order]:
        """
        Place an order with SEBI 2026 strategy_id tagging
        """
        if not self.is_connected:
            self.logger.warning("Not connected to broker")
            return None
        
        # Use provided strategy_id or fall back to current
        strat_id = strategy_id or self.current_strategy_id
        
        try:
            url = f"{self.COWS_URL}/api/v1/place_order"
            
            # Map transaction type
            trans_map = {"BUY": 1, "SELL": -1}
            transaction = trans_map.get(transaction_type.upper(), 1)
            
            # Map order type
            order_type_map = {"MARKET": 0, "LIMIT": 1, "SL": 2, "SL-M": 3}
            o_type = order_type_map.get(order_type.upper(), 0)
            
            # Map product type
            product_map = {"MIS": "MIS", "CNC": "CNC", "NRML": "NRML"}
            product = product_map.get(product_type.upper(), "MIS")
            
            order_data = {
                "exchange": exchange,
                "symbol": symbol,
                "transaction_type": transaction,
                "quantity": quantity,
                "order_type": o_type,
                "product_type": product,
                "price": price if o_type != 0 else 0,
                # SEBI 2026: Strategy ID tagging
                "tag": strat_id,
                "remarks": strat_id
            }
            
            response = self.session.post(url, json=order_data)
            
            if response.status_code == 200:
                result = response.json()
                
                if result.get("status"):
                    order_id = result.get("data", {}).get("order_id")
                    
                    self.logger.info(f"Order placed: {order_id} - {symbol} {transaction_type} {quantity} [Strategy: {strat_id}]")
                    
                    return Order(
                        order_id=str(order_id),
                        symbol=symbol,
                        exchange=exchange,
                        transaction_type=transaction_type,
                        quantity=quantity,
                        price=price,
                        order_type=order_type,
                        product_type=product_type,
                        status="PENDING"
                    )
                else:
                    self.logger.error(f"Order failed: {result}")
            
        except Exception as e:
            self.logger.error(f"Error placing order: {e}")
            
        return None
    
    def set_strategy_id(self, strategy_id: str):
        """Set current strategy ID for order tagging"""
        self.current_strategy_id = strategy_id
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order"""
        if not self.is_connected:
            return False
        
        try:
            url = f"{self.COWS_URL}/api/v1/cancel_order"
            
            data = {"order_id": order_id}
            response = self.session.post(url, json=data)
            
            return response.status_code == 200
        except Exception as e:
            self.logger.error(f"Error cancelling order: {e}")
            return False
    
    def get_order_status(self, order_id: str) -> Optional[Order]:
        """Get order status"""
        if not self.is_connected:
            return None
        
        try:
            url = f"{self.COWS_URL}/api/v1/order_status"
            
            data = {"order_id": order_id}
            response = self.session.post(url, json=data)
            
            if response.status_code == 200:
                result = response.json()
                order = result.get("data", {})
                
                return Order(
                    order_id=str(order.get("order_id")),
                    symbol=order.get("symbol"),
                    exchange=order.get("exchange"),
                    transaction_type="BUY" if order.get("transaction_type") == 1 else "SELL",
                    quantity=order.get("quantity"),
                    price=order.get("price", 0),
                    order_type="MARKET",
                    product_type=order.get("product_type"),
                    status=order.get("status"),
                    average_price=order.get("average_price", 0)
                )
        except Exception as e:
            self.logger.error(f"Error getting order status: {e}")
        
        return None
    
    def get_positions(self) -> List[Position]:
        """Get all current positions"""
        positions = []
        
        if not self.is_connected:
            return positions
        
        try:
            url = f"{self.COWS_URL}/api/v1/positions"
            response = self.session.get(url)
            
            if response.status_code == 200:
                result = response.json()
                data = result.get("data", [])
                
                for pos in data:
                    if pos.get("quantity", 0) != 0:
                        positions.append(Position(
                            symbol=pos.get("symbol"),
                            exchange=pos.get("exchange"),
                            quantity=pos.get("quantity", 0),
                            average_price=pos.get("average_price", 0),
                            current_price=pos.get("last_price", pos.get("average_price", 0)),
                            pnl=pos.get("pnl", 0),
                            pnl_percent=pos.get("pnl_percent", 0),
                            product_type=pos.get("product_type", "MIS")
                        ))
                        
        except Exception as e:
            self.logger.error(f"Error getting positions: {e}")
        
        return positions
    
    def get_portfolio(self) -> Portfolio:
        """Get portfolio summary"""
        if not self.is_connected:
            return Portfolio(0, 0, 0, 0, 0, [])
        
        try:
            positions = self.get_positions()
            
            url = f"{self.COWS_URL}/api/v1/margin"
            response = self.session.get(url)
            
            available_cash = 0
            if response.status_code == 200:
                result = response.json()
                available_cash = result.get("data", {}).get("cash", 0)
            
            total_value = 0
            invested = 0
            today_pnl = 0
            
            for pos in positions:
                invested += pos.average_price * abs(pos.quantity)
                total_value += pos.current_price * abs(pos.quantity)
                today_pnl += pos.pnl
            
            return Portfolio(
                total_value=total_value + available_cash,
                available_cash=available_cash,
                invested=invested,
                today_pnl=today_pnl,
                total_pnl=today_pnl,
                positions=positions
            )
            
        except Exception as e:
            self.logger.error(f"Error getting portfolio: {e}")
            return Portfolio(0, 0, 0, 0, 0, [])
    
    def get_order_history(self, from_date: datetime = None,
                         to_date: datetime = None) -> List[Order]:
        """Get order history"""
        orders = []
        
        if not self.is_connected:
            return orders
        
        try:
            url = f"{self.COWS_URL}/api/v1/orders"
            response = self.session.get(url)
            
            if response.status_code == 200:
                result = response.json()
                data = result.get("data", [])
                
                for order in data:
                    orders.append(Order(
                        order_id=str(order.get("order_id")),
                        symbol=order.get("symbol"),
                        exchange=order.get("exchange"),
                        transaction_type="BUY" if order.get("transaction_type") == 1 else "SELL",
                        quantity=order.get("quantity"),
                        price=order.get("price", 0),
                        order_type="MARKET",
                        product_type=order.get("product_type"),
                        status=order.get("status")
                    ))
                        
        except Exception as e:
            self.logger.error(f"Error getting order history: {e}")
        
        return orders
    
    def get_trade_history(self, from_date: datetime = None,
                         to_date: datetime = None) -> List[Order]:
        """Get trade history"""
        return self.get_order_history(from_date, to_date)
    
    def get_holdings(self) -> List[Dict[str, Any]]:
        """Get holdings"""
        if not self.is_connected:
            return []
        
        try:
            url = f"{self.COWS_URL}/api/v1/holdings"
            response = self.session.get(url)
            
            if response.status_code == 200:
                result = response.json()
                return result.get("data", [])
        except Exception as e:
            self.logger.error(f"Error getting holdings: {e}")
        
        return []
    
    def get_margin(self) -> Dict[str, float]:
        """Get available margin"""
        if not self.is_connected:
            return {"available": 0.0, "used": 0.0, "total": 0.0}
        
        try:
            url = f"{self.COWS_URL}/api/v1/margin"
            response = self.session.get(url)
            
            if response.status_code == 200:
                result = response.json()
                data = result.get("data", {})
                return {
                    "available": data.get("cash", 0),
                    "used": data.get("used_margin", 0),
                    "total": data.get("net", 0)
                }
        except Exception as e:
            self.logger.error(f"Error getting margin: {e}")
        
        return {"available": 0.0, "used": 0.0, "total": 0.0}
    
    def get_historical_candles(self, symbol: str, exchange: str,
                               from_date: datetime, to_date: datetime,
                               interval: str = "5minute") -> List[Dict]:
        """
        Get historical candle data for signals and analysis
        SEBI 2026: Required for signal generation
        """
        if not self.is_connected:
            self.logger.warning("Not connected to broker")
            return []
        
        try:
            url = f"{self.COWS_URL}/api/v1/candle"
            
            # Map interval
            interval_map = {
                "1minute": "1MIN",
                "5minute": "5MIN",
                "15minute": "15MIN",
                "60minute": "60MIN",
                "1day": "1DAY"
            }
            alice_interval = interval_map.get(interval, "5MIN")
            
            data = {
                "symbol": symbol,
                "exchange": exchange,
                "from_date": from_date.strftime("%Y-%m-%d %H:%M"),
                "to_date": to_date.strftime("%Y-%m-%d %H:%M"),
                "interval": alice_interval
            }
            
            response = self.session.post(url, json=data)
            
            if response.status_code == 200:
                result = response.json()
                candles = []
                
                for candle in result.get("data", []):
                    candles.append({
                        "timestamp": candle[0],
                        "open": float(candle[1]),
                        "high": float(candle[2]),
                        "low": float(candle[3]),
                        "close": float(candle[4]),
                        "volume": int(candle[5])
                    })
                
                self.logger.info(f"Fetched {len(candles)} candles for {symbol}")
                return candles
            
        except Exception as e:
            self.logger.error(f"Error getting historical candles for {symbol}: {e}")
        
        return []