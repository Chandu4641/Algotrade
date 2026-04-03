"""
Zerodha Kite Broker Implementation
==================================
Implements broker interface for Zerodha Kite Connect API
"""

from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
import logging

from .base import BaseBroker, Order, Position, Portfolio, Quote

try:
    from kiteconnect import KiteConnect
    KITE_AVAILABLE = True
except ImportError:
    KITE_AVAILABLE = False


class ZerodhaBroker(BaseBroker):
    """
    Zerodha Kite Connect broker implementation
    """
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.kite = None
        self.api_key = config.get("api_key", "")
        self.api_secret = config.get("api_secret", "")
        self.user_id = config.get("user_id", "")
        self.password = config.get("password", "")
        self.totp_secret = config.get("totp_secret", "")
        
    def connect(self) -> bool:
        """
        Connect to Zerodha Kite API
        """
        if not KITE_AVAILABLE:
            self.logger.error("KiteConnect library not installed. Install with: pip install kiteconnect")
            return False
            
        try:
            self.kite = KiteConnect(api_key=self.api_key)
            
            # If we have credentials, try to generate session
            if self.api_secret:
                # For manual login, user needs to authenticate via browser
                # This will generate a request token which needs to be exchanged
                self.logger.info(f"Open this URL in browser: {self.kite.login_url()}")
                self.logger.info("After login, provide the request token")
                
            self.is_connected = True
            self.logger.info("Zerodha Kite connected successfully")
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to connect to Zerodha: {e}")
            return False
    
    def authenticate(self, request_token: str) -> bool:
        """
        Authenticate with request token from browser login
        
        Args:
            request_token: Request token from Kite login URL
            
        Returns:
            True if authenticated successfully
        """
        try:
            data = self.kite.generate_session(request_token, api_secret=self.api_secret)
            self.access_token = data["access_token"]
            self.kite.set_access_token(self.access_token)
            self.is_connected = True
            self.logger.info("Zerodha authentication successful")
            return True
        except Exception as e:
            self.logger.error(f"Authentication failed: {e}")
            return False
    
    def disconnect(self) -> bool:
        """Disconnect from Zerodha"""
        self.is_connected = False
        self.access_token = None
        self.logger.info("Disconnected from Zerodha")
        return True
    
    def get_quote(self, symbol: str, exchange: str = "NSE") -> Optional[Quote]:
        """Get quote for a symbol"""
        if not self.is_connected:
            self.logger.warning("Not connected to broker")
            return None
            
        try:
            instruments = f"{exchange}:{symbol}"
            data = self.kite.quote(instruments)
            
            if instruments in data:
                q = data[instruments]
                return Quote(
                    symbol=symbol,
                    exchange=exchange,
                    last_price=q.get("last_price", 0),
                    open=q.get("open", 0),
                    high=q.get("high", 0),
                    low=q.get("low", 0),
                    close=q.get("close", 0),
                    volume=q.get("volume", 0),
                    bid=q.get("bid", {}).get("price", 0),
                    ask=q.get("ask", {}).get("price", 0)
                )
        except Exception as e:
            self.logger.error(f"Error getting quote for {symbol}: {e}")
            
        return None
    
    def get_quotes(self, symbols: List[str], exchange: str = "NSE") -> Dict[str, Quote]:
        """Get quotes for multiple symbols"""
        quotes = {}
        
        if not self.is_connected:
            return quotes
            
        try:
            instruments = [f"{exchange}:{symbol}" for symbol in symbols]
            data = self.kite.quote(instruments)
            
            for symbol in symbols:
                instrument = f"{exchange}:{symbol}"
                if instrument in data:
                    q = data[instrument]
                    quotes[symbol] = Quote(
                        symbol=symbol,
                        exchange=exchange,
                        last_price=q.get("last_price", 0),
                        open=q.get("open", 0),
                        high=q.get("high", 0),
                        low=q.get("low", 0),
                        close=q.get("close", 0),
                        volume=q.get("volume", 0),
                        bid=q.get("bid", {}).get("price", 0),
                        ask=q.get("ask", {}).get("price", 0)
                    )
        except Exception as e:
            self.logger.error(f"Error getting quotes: {e}")
            
        return quotes
    
    def place_order(self, symbol: str, exchange: str, transaction_type: str,
                   quantity: int, order_type: str = "MARKET",
                   product_type: str = "MIS", price: float = 0.0,
                   strategy_id: str = "") -> Optional[Order]:
        """Place an order with SEBI 2026 strategy_id tagging"""
        if not self.is_connected:
            self.logger.warning("Not connected to broker")
            return None
            
        try:
            # Map order types
            kite_order_type = order_type
            if order_type == "SL-M":
                kite_order_type = "SLM"
                
            # Map transaction types
            kite_transaction = transaction_type.upper()
            
            # Map product types
            kite_product = product_type
            if product_type == "INTRADAY":
                kite_product = "MIS"
            
            order_params = {
                "tradingsymbol": symbol,
                "exchange": exchange,
                "transaction_type": kite_transaction,
                "quantity": quantity,
                "order_type": kite_order_type,
                "product": kite_product,
            }
            
            if order_type in ["LIMIT", "SL", "SL-M"]:
                order_params["price"] = price
            
            # SEBI 2026: Add tag/remark with strategy_id
            if strategy_id:
                order_params["tag"] = strategy_id
            
            order_id = self.kite.place_order(**order_params)
            
            self.logger.info(f"Order placed: {order_id} - {symbol} {transaction_type} {quantity} @ {order_type}")
            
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
            
        except Exception as e:
            self.logger.error(f"Error placing order: {e}")
            return None
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancel an order"""
        if not self.is_connected:
            return False
            
        try:
            self.kite.cancel_order(order_id=order_id, variety="regular")
            self.logger.info(f"Order cancelled: {order_id}")
            return True
        except Exception as e:
            self.logger.error(f"Error cancelling order: {e}")
            return False
    
    def get_order_status(self, order_id: str) -> Optional[Order]:
        """Get order status"""
        if not self.is_connected:
            return None
            
        try:
            orders = self.kite.orders()
            for order in orders:
                if str(order["order_id"]) == str(order_id):
                    return Order(
                        order_id=str(order["order_id"]),
                        symbol=order["tradingsymbol"],
                        exchange=order["exchange"],
                        transaction_type=order["transaction_type"],
                        quantity=order["quantity"],
                        price=order.get("price", 0),
                        order_type=order["order_type"],
                        product_type=order["product"],
                        status=order["status"],
                        average_price=order.get("average_price", 0),
                        filled_quantity=order.get("filled_quantity", 0),
                        pending_quantity=order.get("pending_quantity", 0)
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
            # Get day positions
            day_positions = self.kite.positions()["day"]
            
            for pos in day_positions:
                if pos["quantity"] != 0:
                    pnl = pos["pnl"]
                    avg_price = pos["average_price"]
                    current_price = pos["last_price"]
                    pnl_percent = (pnl / (avg_price * abs(pos["quantity"]))) * 100 if avg_price > 0 else 0
                    
                    positions.append(Position(
                        symbol=pos["tradingsymbol"],
                        exchange=pos["exchange"],
                        quantity=pos["quantity"],
                        average_price=avg_price,
                        current_price=current_price,
                        pnl=pnl,
                        pnl_percent=pnl_percent,
                        product_type=pos["product"]
                    ))
                    
        except Exception as e:
            self.logger.error(f"Error getting positions: {e}")
            
        return positions
    
    def get_portfolio(self) -> Portfolio:
        """Get portfolio summary"""
        if not self.is_connected:
            return Portfolio(0, 0, 0, 0, 0, [])
            
        try:
            margins = self.kite.margins()
            positions = self.get_positions()
            
            total_value = 0
            invested = 0
            today_pnl = 0
            
            for pos in positions:
                pos_value = pos.current_price * abs(pos.quantity)
                invested += pos.average_price * abs(pos.quantity)
                total_value += pos_value
                today_pnl += pos.pnl
            
            available_cash = margins.get("equity", {}).get("available", 0)
            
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
            if from_date is None:
                from_date = datetime.now() - timedelta(days=30)
            if to_date is None:
                to_date = datetime.now()
                
            all_orders = self.kite.orders()
            
            for order in all_orders:
                order_time = datetime.strptime(order["order_timestamp"], "%Y-%m-%d %H:%M:%S")
                if from_date <= order_time <= to_date:
                    orders.append(Order(
                        order_id=str(order["order_id"]),
                        symbol=order["tradingsymbol"],
                        exchange=order["exchange"],
                        transaction_type=order["transaction_type"],
                        quantity=order["quantity"],
                        price=order.get("price", 0),
                        order_type=order["order_type"],
                        product_type=order["product"],
                        status=order["status"],
                        average_price=order.get("average_price", 0),
                        timestamp=order_time
                    ))
                    
        except Exception as e:
            self.logger.error(f"Error getting order history: {e}")
            
        return orders
    
    def get_trade_history(self, from_date: datetime = None,
                         to_date: datetime = None) -> List[Order]:
        """Get trade history (filled orders)"""
        trades = []
        
        if not self.is_connected:
            return trades
            
        try:
            if from_date is None:
                from_date = datetime.now() - timedelta(days=30)
            if to_date is None:
                to_date = datetime.now()
                
            all_trades = self.kite.trades()
            
            for trade in all_trades:
                trade_time = datetime.strptime(trade["trade_timestamp"], "%Y-%m-%d %H:%M:%S")
                if from_date <= trade_time <= to_date:
                    trades.append(Order(
                        order_id=str(trade["trade_id"]),
                        symbol=trade["tradingsymbol"],
                        exchange=trade["exchange"],
                        transaction_type=trade["transaction_type"],
                        quantity=trade["quantity"],
                        price=trade["price"],
                        order_type="MARKET",  # Trades are always filled at market
                        product_type=trade["product"],
                        status="COMPLETED",
                        average_price=trade["price"],
                        filled_quantity=trade["quantity"],
                        timestamp=trade_time
                    ))
                    
        except Exception as e:
            self.logger.error(f"Error getting trade history: {e}")
            
        return trades
    
    def get_holdings(self) -> List[Dict[str, Any]]:
        """Get holdings (delivery positions)"""
        if not self.is_connected:
            return []
            
        try:
            return self.kite.holdings()
        except Exception as e:
            self.logger.error(f"Error getting holdings: {e}")
            return []
    
    def get_margin(self) -> Dict[str, float]:
        """Get available margin"""
        if not self.is_connected:
            return {"available": 0.0, "used": 0.0, "total": 0.0}
            
        try:
            margins = self.kite.margins()
            equity = margins.get("equity", {})
            return {
                "available": equity.get("available", 0),
                "used": equity.get("used", 0),
                "total": equity.get("net", 0)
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
            # Convert datetime to timestamp for Kite API
            from_str = from_date.strftime("%Y-%m-%d")
            to_str = to_date.strftime("%Y-%m-%d")
            
            # Map interval
            interval_map = {
                "1minute": "1minute",
                "5minute": "5minute",
                "15minute": "15minute",
                "60minute": "60minute",
                "1day": "day"
            }
            kite_interval = interval_map.get(interval, "5minute")
            
            # Get instrument token (need to get from master contract)
            instrument = f"{exchange}:{symbol}"
            
            data = self.kite.historical(
                instrument, from_str, to_str, kite_interval
            )
            
            candles = []
            for candle in data.get("candles", []):
                candles.append({
                    "timestamp": candle[0],
                    "open": candle[1],
                    "high": candle[2],
                    "low": candle[3],
                    "close": candle[4],
                    "volume": candle[5]
                })
            
            self.logger.info(f"Fetched {len(candles)} candles for {symbol}")
            return candles
            
        except Exception as e:
            self.logger.error(f"Error getting historical candles for {symbol}: {e}")
            return []
