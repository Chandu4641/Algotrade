"""
Test Simulator
==============
Generates fake "Pharma" price data for Sunday/testing
Web Dashboard displays this fake data as if it were live
"""

import time
import random
import threading
from datetime import datetime, timedelta
from typing import Dict, List
import json


class PharmaStockSimulator:
    """
    Simulates Pharma stock prices for testing
    Used on weekends or for testing without live market
    """
    
    # Top 5 Pharma stocks from Top-Down selection
    STOCKS = ["SUNPHARMA", "DIVISLAB", "CIPLA", "DRREDDY", "ALKEM"]
    
    # Base prices for simulation
    BASE_PRICES = {
        "SUNPHARMA": 1250.0,
        "DIVISLAB": 5800.0,
        "CIPLA": 1400.0,
        "DRREDDY": 6200.0,
        "ALKEM": 5100.0,
    }
    
    def __init__(self):
        self.prices = self.BASE_PRICES.copy()
        self.is_running = False
        self.update_interval = 3  # seconds
    
    def start(self):
        """Start the simulation"""
        self.is_running = True
        self._simulation_thread = threading.Thread(target=self._run_simulation, daemon=True)
        self._simulation_thread.start()
        print("[Simulator] Started - Generating fake Pharma data")
    
    def stop(self):
        """Stop the simulation"""
        self.is_running = False
    
    def _run_simulation(self):
        """Run price simulation"""
        while self.is_running:
            # Update prices with random walk
            for symbol in self.STOCKS:
                base_price = self.BASE_PRICES[symbol]
                current = self.prices[symbol]
                
                # Random walk: -0.5% to +0.5% per tick
                change_pct = random.uniform(-0.5, 0.5) / 100
                new_price = current * (1 + change_pct)
                
                # Keep within reasonable bounds (±10% of base)
                min_price = base_price * 0.9
                max_price = base_price * 1.1
                new_price = max(min_price, min(max_price, new_price))
                
                self.prices[symbol] = round(new_price, 2)
            
            time.sleep(self.update_interval)
    
    def get_current_prices(self) -> Dict[str, float]:
        """Get current simulated prices"""
        return self.prices.copy()
    
    def get_historical_candles(self, symbol: str, count: int = 100) -> List[Dict]:
        """Generate historical candle data for testing"""
        candles = []
        base_price = self.BASE_PRICES.get(symbol, 1000.0)
        
        now = datetime.now()
        
        for i in range(count):
            # Go back in time (5-minute intervals)
            timestamp = now - timedelta(minutes=5 * (count - i))
            
            # Generate OHLC with some variance
            open_price = base_price + random.uniform(-50, 50)
            close_price = open_price + random.uniform(-30, 30)
            high_price = max(open_price, close_price) + random.uniform(0, 20)
            low_price = min(open_price, close_price) - random.uniform(0, 20)
            volume = random.randint(50000, 200000)
            
            candles.append({
                "timestamp": timestamp.isoformat(),
                "open": round(open_price, 2),
                "high": round(high_price, 2),
                "low": round(low_price, 2),
                "close": round(close_price, 2),
                "volume": volume
            })
            
            # Move base price for next candle
            base_price = close_price
        
        return candles


class TestSimulator:
    """
    Main test simulator for Sunday testing
    Integrates with web dashboard
    """
    
    def __init__(self):
        self.stock_simulator = PharmaStockSimulator()
        self.trades = []
        self.positions = []
        self.daily_pnl = 0.0
        self.capital = 100000.0
        self.is_running = False
        
        # Fake trade signals
        self._trade_signals = []
    
    def start(self):
        """Start the test simulator"""
        self.is_running = True
        self.stock_simulator.start()
        print("[TestSimulator] Started - Bot will trade with fake data")
        print("[TestSimulator] Web Dashboard: http://localhost:5000")
        
        # Start generating fake trades
        self._start_fake_trading()
    
    def stop(self):
        """Stop the test simulator"""
        self.is_running = False
        self.stock_simulator.stop()
        print("[TestSimulator] Stopped")
    
    def _start_fake_trading(self):
        """Generate fake trades periodically"""
        def fake_trade_loop():
            while self.is_running:
                # Generate a fake trade every 15-30 seconds
                time.sleep(random.randint(15, 30))
                
                if not self.is_running:
                    break
                
                # Random trade
                stocks = PharmaStockSimulator.STOCKS
                symbol = random.choice(stocks)
                price = self.stock_simulator.prices[symbol]
                quantity = random.randint(1, 5)
                signal = random.choice(["BUY", "SELL"])
                
                trade = {
                    "symbol": symbol,
                    "signal": signal,
                    "quantity": quantity,
                    "entry_price": price,
                    "pnl": random.uniform(-500, 800) if signal == "SELL" else 0,
                    "timestamp": datetime.now().isoformat()
                }
                
                self.trades.append(trade)
                
                # Update positions
                if signal == "BUY":
                    self.positions.append({
                        "symbol": symbol,
                        "quantity": quantity,
                        "entry_price": price,
                        "current_price": price
                    })
                else:
                    # Close a position
                    self.positions = [p for p in self.positions if p["symbol"] != symbol]
                
                # Update P&L
                self.daily_pnl += trade["pnl"]
                
                print(f"[Simulator] Trade: {signal} {quantity} {symbol} @ Rs.{price:.2f}")
        
        thread = threading.Thread(target=fake_trade_loop, daemon=True)
        thread.start()
    
    def get_dashboard_data(self) -> Dict:
        """Get data for web dashboard"""
        positions = []
        for pos in self.positions:
            current_price = self.stock_simulator.prices.get(pos["symbol"], pos["entry_price"])
            pnl = (current_price - pos["entry_price"]) * pos["quantity"]
            positions.append({
                "symbol": pos["symbol"],
                "quantity": pos["quantity"],
                "entry_price": pos["entry_price"],
                "current_price": current_price
            })
        
        return {
            "is_running": self.is_running,
            "mode": "TEST (Simulation)",
            "capital": self.capital,
            "daily_pnl": self.daily_pnl,
            "positions": positions,
            "trades": self.trades[-20:],  # Last 20 trades
            "market_status": "MARKET OPEN (TEST MODE)",
            "last_update": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }


# Global simulator instance
_simulator = None


def start_test_mode():
    """Start test mode with fake data"""
    global _simulator
    _simulator = TestSimulator()
    _simulator.start()
    return _simulator


def get_simulator():
    """Get the simulator instance"""
    return _simulator


def stop_test_mode():
    """Stop test mode"""
    global _simulator
    if _simulator:
        _simulator.stop()
        _simulator = None


if __name__ == "__main__":
    print("=" * 60)
    print("  TEST SIMULATOR - Fake Pharma Data for Sunday Testing")
    print("=" * 60)
    print("")
    print("Starting test simulator...")
    print("Open http://localhost:5000 to see the dashboard with fake data")
    print("")
    
    simulator = start_test_mode()
    
    try:
        while True:
            time.sleep(5)
            data = simulator.get_dashboard_data()
            print(f"[Update] P&L: Rs.{data['daily_pnl']:.2f} | Positions: {len(data['positions'])} | Trades: {len(data['trades'])}")
    except KeyboardInterrupt:
        print("\nStopping simulator...")
        stop_test_mode()