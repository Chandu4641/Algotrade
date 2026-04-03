"""
Portfolio Tracker
=================
Tracks portfolio positions and performance
"""

import logging
import json
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from datetime import datetime, date
from pathlib import Path
import csv
import sys

# Handle imports for script vs module
if __name__ == '__main__' or '.reporting.' not in __name__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from brokers.base import BaseBroker, Position, Portfolio
    from config import DatabaseConfig, ReportingConfig
else:
    from ..brokers.base import BaseBroker, Position, Portfolio
    from ..config import DatabaseConfig, ReportingConfig


@dataclass
class TradeRecord:
    """Record of a completed trade"""
    trade_id: str
    symbol: str
    exchange: str
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    quantity: int
    transaction_type: str  # BUY or SELL
    pnl: float
    pnl_percent: float
    exit_reason: str  # STOP_LOSS, TARGET, MANUAL, SQUARE_OFF
    
    
@dataclass
class DailySummary:
    """Daily trading summary"""
    date: date
    total_trades: int
    winning_trades: int
    losing_trades: int
    total_pnl: float
    largest_win: float
    largest_loss: float
    initial_capital: float
    final_capital: float
    
    @property
    def win_rate(self) -> float:
        if self.total_trades == 0:
            return 0.0
        return (self.winning_trades / self.total_trades) * 100


class PortfolioTracker:
    """
    Tracks portfolio positions, trade history, and generates reports
    """
    
    def __init__(self, broker: BaseBroker, config: ReportingConfig = None):
        self.broker = broker
        self.config = config or ReportingConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
        # Data storage
        self.trade_history: List[TradeRecord] = []
        self.daily_summaries: List[DailySummary] = []
        
        # Current state
        self.initial_capital = 0.0
        self.current_capital = 0.0
        self.session_pnl = 0.0
        
    def initialize(self, capital: float):
        """Initialize tracker with starting capital"""
        self.initial_capital = capital
        self.current_capital = capital
        self.logger.info(f"Portfolio tracker initialized with capital: {capital}")
    
    def record_trade(self, trade: TradeRecord):
        """Record a completed trade"""
        self.trade_history.append(trade)
        self.session_pnl += trade.pnl
        self.current_capital += trade.pnl
        
        self.logger.info(f"Trade recorded: {trade.symbol} P&L: {trade.pnl:.2f}")
    
    def get_current_positions(self) -> List[Position]:
        """Get current open positions"""
        return self.broker.get_positions()
    
    def get_portfolio_value(self) -> float:
        """Get total portfolio value"""
        portfolio = self.broker.get_portfolio()
        return portfolio.total_value
    
    def get_session_pnl(self) -> float:
        """Get session P&L"""
        return self.session_pnl
    
    def get_open_pnl(self) -> float:
        """Get unrealized P&L from open positions"""
        positions = self.get_current_positions()
        return sum(pos.pnl for pos in positions)
    
    def get_total_pnl(self) -> float:
        """Get total P&L (realized + unrealized)"""
        return self.session_pnl + self.get_open_pnl()
    
    def get_trade_stats(self) -> Dict[str, Any]:
        """Get trading statistics"""
        if not self.trade_history:
            return {
                "total_trades": 0,
                "winning_trades": 0,
                "losing_trades": 0,
                "win_rate": 0.0,
                "total_pnl": 0.0,
                "avg_profit": 0.0,
                "avg_loss": 0.0,
                "profit_factor": 0.0
            }
        
        wins = [t for t in self.trade_history if t.pnl > 0]
        losses = [t for t in self.trade_history if t.pnl < 0]
        
        total_pnl = sum(t.pnl for t in self.trade_history)
        total_wins = sum(t.pnl for t in wins)
        total_losses = abs(sum(t.pnl for t in losses))
        
        avg_profit = sum(t.pnl for t in wins) / len(wins) if wins else 0
        avg_loss = sum(t.pnl for t in losses) / len(losses) if losses else 0
        
        profit_factor = total_wins / total_losses if total_losses > 0 else 0
        
        return {
            "total_trades": len(self.trade_history),
            "winning_trades": len(wins),
            "losing_trades": len(losses),
            "win_rate": (len(wins) / len(self.trade_history)) * 100 if self.trade_history else 0,
            "total_pnl": total_pnl,
            "avg_profit": avg_profit,
            "avg_loss": avg_loss,
            "profit_factor": profit_factor,
            "largest_win": max((t.pnl for t in wins), default=0),
            "largest_loss": min((t.pnl for t in losses), default=0)
        }
    
    def get_daily_summary(self) -> DailySummary:
        """Get today's trading summary"""
        today = date.today()
        
        today_trades = [t for t in self.trade_history 
                       if t.exit_time.date() == today]
        
        if not today_trades:
            return DailySummary(
                date=today,
                total_trades=0,
                winning_trades=0,
                losing_trades=0,
                total_pnl=0.0,
                largest_win=0.0,
                largest_loss=0.0,
                initial_capital=self.initial_capital,
                final_capital=self.current_capital
            )
        
        wins = [t for t in today_trades if t.pnl > 0]
        losses = [t for t in today_trades if t.pnl < 0]
        
        return DailySummary(
            date=today,
            total_trades=len(today_trades),
            winning_trades=len(wins),
            losing_trades=len(losses),
            total_pnl=sum(t.pnl for t in today_trades),
            largest_win=max((t.pnl for t in wins), default=0),
            largest_loss=min((t.pnl for t in losses), default=0),
            initial_capital=self.initial_capital,
            final_capital=self.current_capital
        )
    
    def save_to_csv(self, filepath: Path):
        """Save trade history to CSV"""
        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            
            # Header
            writer.writerow([
                "Trade ID", "Symbol", "Exchange", "Entry Time", "Exit Time",
                "Entry Price", "Exit Price", "Quantity", "Type", "P&L", 
                "P&L %", "Exit Reason"
            ])
            
            # Data
            for trade in self.trade_history:
                writer.writerow([
                    trade.trade_id,
                    trade.symbol,
                    trade.exchange,
                    trade.entry_time.isoformat(),
                    trade.exit_time.isoformat(),
                    trade.entry_price,
                    trade.exit_price,
                    trade.quantity,
                    trade.transaction_type,
                    trade.pnl,
                    trade.pnl_percent,
                    trade.exit_reason
                ])
        
        self.logger.info(f"Trade history saved to {filepath}")
    
    def save_to_json(self, filepath: Path):
        """Save trade history to JSON"""
        data = {
            "export_date": datetime.now().isoformat(),
            "initial_capital": self.initial_capital,
            "current_capital": self.current_capital,
            "total_pnl": self.get_total_pnl(),
            "trades": [asdict(t) for t in self.trade_history]
        }
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        
        self.logger.info(f"Trade history saved to {filepath}")
    
    def load_from_csv(self, filepath: Path):
        """Load trade history from CSV"""
        self.trade_history = []
        
        with open(filepath, 'r') as f:
            reader = csv.DictReader(f)
            
            for row in reader:
                trade = TradeRecord(
                    trade_id=row["Trade ID"],
                    symbol=row["Symbol"],
                    exchange=row["Exchange"],
                    entry_time=datetime.fromisoformat(row["Entry Time"]),
                    exit_time=datetime.fromisoformat(row["Exit Time"]),
                    entry_price=float(row["Entry Price"]),
                    exit_price=float(row["Exit Price"]),
                    quantity=int(row["Quantity"]),
                    transaction_type=row["Type"],
                    pnl=float(row["P&L"]),
                    pnl_percent=float(row["P&L %"]),
                    exit_reason=row["Exit Reason"]
                )
                self.trade_history.append(trade)
        
        self.logger.info(f"Loaded {len(self.trade_history)} trades from {filepath}")
    
    def reset_session(self):
        """Reset session for new day"""
        self.session_pnl = 0.0
        self.logger.info("Session reset for new trading day")
    
    def generate_daily_report(self) -> str:
        """Generate daily trading report"""
        summary = self.get_daily_summary()
        
        report = f"""
========================================
        DAILY TRADING REPORT
        Date: {summary.date}
========================================

TRADING SUMMARY
----------------
Total Trades:      {summary.total_trades}
Winning Trades:    {summary.winning_trades}
Losing Trades:     {summary.losing_trades}
Win Rate:          {summary.win_rate:.2f}%

P&L SUMMARY
----------
Total P&L:         ₹{summary.total_pnl:.2f}
Largest Win:       ₹{summary.largest_win:.2f}
Largest Loss:      ₹{summary.largest_loss:.2f}

CAPITAL
-------
Initial Capital:   ₹{summary.initial_capital:.2f}
Final Capital:     ₹{summary.final_capital:.2f}
Change:            ₹{summary.final_capital - summary.initial_capital:.2f}
Change %:          {((summary.final_capital - summary.initial_capital) / summary.initial_capital * 100):.2f}%

========================================
"""
        return report
    
    def get_positions_summary(self) -> Dict[str, Any]:
        """Get summary of current positions"""
        positions = self.get_current_positions()
        
        if not positions:
            return {
                "count": 0,
                "total_value": 0.0,
                "total_pnl": 0.0
            }
        
        return {
            "count": len(positions),
            "positions": [
                {
                    "symbol": pos.symbol,
                    "quantity": pos.quantity,
                    "avg_price": pos.average_price,
                    "current_price": pos.current_price,
                    "pnl": pos.pnl,
                    "pnl_percent": pos.pnl_percent
                }
                for pos in positions
            ],
            "total_value": sum(pos.current_price * abs(pos.quantity) for pos in positions),
            "total_pnl": sum(pos.pnl for pos in positions)
        }
