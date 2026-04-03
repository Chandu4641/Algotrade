"""
Report Generator
================
Generates detailed P&L reports and analysis
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime, date, timedelta
from pathlib import Path
import json

from .portfolio import PortfolioTracker, TradeRecord, DailySummary


class ReportGenerator:
    """
    Generates comprehensive trading reports
    """
    
    def __init__(self, tracker: PortfolioTracker):
        self.tracker = tracker
        self.logger = logging.getLogger(self.__class__.__name__)
    
    def generate_performance_report(self) -> str:
        """Generate overall performance report"""
        stats = self.tracker.get_trade_stats()
        
        report = f"""
========================================
        PERFORMANCE REPORT
========================================

TRADE STATISTICS
----------------
Total Trades:          {stats['total_trades']}
Winning Trades:        {stats['winning_trades']}
Losing Trades:         {stats['losing_trades']}
Win Rate:              {stats['win_rate']:.2f}%

P&L METRICS
------------
Total P&L:             ₹{stats['total_pnl']:.2f}
Average Profit:        ₹{stats['avg_profit']:.2f}
Average Loss:          ₹{stats['avg_loss']:.2f}
Largest Win:           ₹{stats['largest_win']:.2f}
Largest Loss:          ₹{stats['largest_loss']:.2f}
Profit Factor:         {stats['profit_factor']:.2f}

========================================
"""
        return report
    
    def generate_risk_report(self, risk_metrics: Any) -> str:
        """Generate risk metrics report"""
        report = f"""
========================================
        RISK MANAGEMENT REPORT
========================================

CAPITAL STATUS
--------------
Current Capital:       ₹{risk_metrics.current_capital:.2f}
Peak Capital:          ₹{risk_metrics.peak_capital:.2f}
Daily P&L:             ₹{risk_metrics.daily_pnl:.2f}
Daily Loss %:          {risk_metrics.daily_loss_percent:.2f}%
Drawdown %:            {risk_metrics.drawdown_percent:.2f}%

LIMITS
------
Max Daily Loss:        ₹{risk_metrics.max_daily_loss:.2f}
Max Drawdown:          ₹{risk_metrics.max_drawdown:.2f}
Max Positions:         {risk_metrics.max_positions}
Current Positions:    {risk_metrics.current_positions}
Max Trades/Day:        {risk_metrics.max_trades}
Current Trades:        {risk_metrics.current_trades}
Risk per Trade:        ₹{risk_metrics.risk_per_trade:.2f}

========================================
"""
        return report
    
    def generate_positions_report(self) -> str:
        """Generate current positions report"""
        positions = self.tracker.get_positions_summary()
        
        if positions["count"] == 0:
            return "No open positions"
        
        report = f"""
========================================
        CURRENT POSITIONS
========================================

Total Positions: {positions['count']}
Total Value:     ₹{positions['total_value']:.2f}
Total P&L:       ₹{positions['total_pnl']:.2f}

"""
        
        for pos in positions.get("positions", []):
            report += f"""
{pos['symbol']}
  Qty: {pos['quantity']} | Avg: ₹{pos['avg_price']:.2f} | Curr: ₹{pos['current_price']:.2f}
  P&L: ₹{pos['pnl']:.2f} ({pos['pnl_percent']:.2f}%)
"""
        
        report += "========================================"
        
        return report
    
    def generate_comprehensive_report(self, risk_metrics: Any = None) -> str:
        """Generate complete trading report"""
        performance = self.generate_performance_report()
        positions = self.generate_positions_report()
        
        report = f"""
{'='*50}
       ALGO TRADING BOT - COMPREHENSIVE REPORT
{'='*50}
Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

{performance}

{positions}
"""
        
        if risk_metrics:
            report += f"\n{self.generate_risk_report(risk_metrics)}"
        
        return report
    
    def save_html_report(self, filepath: Path, risk_metrics: Any = None):
        """Save report as HTML"""
        stats = self.tracker.get_trade_stats()
        positions = self.tracker.get_positions_summary()
        
        html = f"""
<!DOCTYPE html>
<html>
<head>
    <title>Trading Bot Report</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; }}
        h1, h2 {{ color: #333; }}
        table {{ border-collapse: collapse; width: 100%; margin: 10px 0; }}
        th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
        th {{ background-color: #4CAF50; color: white; }}
        .positive {{ color: green; }}
        .negative {{ color: red; }}
        .summary-box {{ background: #f0f0f0; padding: 15px; margin: 10px 0; }}
    </style>
</head>
<body>
    <h1>Algo Trading Bot Report</h1>
    <p>Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
    
    <h2>Performance Summary</h2>
    <div class="summary-box">
        <p><strong>Total Trades:</strong> {stats['total_trades']}</p>
        <p><strong>Win Rate:</strong> {stats['win_rate']:.2f}%</p>
        <p class="{('positive' if stats['total_pnl'] > 0 else 'negative')}">
            <strong>Total P&L:</strong> ₹{stats['total_pnl']:.2f}
        </p>
        <p><strong>Profit Factor:</strong> {stats['profit_factor']:.2f}</p>
    </div>
    
    <h2>Current Positions</h2>
    <table>
        <tr>
            <th>Symbol</th>
            <th>Quantity</th>
            <th>Avg Price</th>
            <th>Current Price</th>
            <th>P&L</th>
            <th>P&L %</th>
        </tr>
"""
        
        for pos in positions.get("positions", []):
            pnl_class = "positive" if pos["pnl"] > 0 else "negative"
            html += f"""
        <tr>
            <td>{pos['symbol']}</td>
            <td>{pos['quantity']}</td>
            <td>₹{pos['avg_price']:.2f}</td>
            <td>₹{pos['current_price']:.2f}</td>
            <td class="{pnl_class}">₹{pos['pnl']:.2f}</td>
            <td class="{pnl_class}">{pos['pnl_percent']:.2f}%</td>
        </tr>
"""
        
        html += """
    </table>
</body>
</html>
"""
        
        with open(filepath, 'w') as f:
            f.write(html)
        
        self.logger.info(f"HTML report saved to {filepath}")
    
    def export_trades_json(self, filepath: Path):
        """Export all trades to JSON"""
        trades_data = []
        
        for trade in self.tracker.trade_history:
            trades_data.append({
                "trade_id": trade.trade_id,
                "symbol": trade.symbol,
                "exchange": trade.exchange,
                "entry_time": trade.entry_time.isoformat(),
                "exit_time": trade.exit_time.isoformat(),
                "entry_price": trade.entry_price,
                "exit_price": trade.exit_price,
                "quantity": trade.quantity,
                "transaction_type": trade.transaction_type,
                "pnl": trade.pnl,
                "pnl_percent": trade.pnl_percent,
                "exit_reason": trade.exit_reason
            })
        
        data = {
            "export_date": datetime.now().isoformat(),
            "total_trades": len(trades_data),
            "trades": trades_data
        }
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
        
        self.logger.info(f"Trades exported to {filepath}")
    
    def export_trades_csv(self, filepath: Path):
        """Export all trades to CSV"""
        self.tracker.save_to_csv(filepath)
    
    def get_equity_curve(self, days: int = 30) -> List[Dict]:
        """Get equity curve data for charting"""
        # This would need to be implemented with historical data
        # For now, return placeholder
        return []
    
    def calculate_sharpe_ratio(self, returns: List[float]) -> float:
        """Calculate Sharpe ratio"""
        if not returns or len(returns) < 2:
            return 0.0
        
        avg_return = sum(returns) / len(returns)
        
        # Calculate standard deviation
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        std_dev = variance ** 0.5
        
        if std_dev == 0:
            return 0.0
        
        # Annualize (assuming daily returns)
        sharpe = (avg_return / std_dev) * (252 ** 0.5)
        
        return sharpe
    
    def calculate_max_drawdown(self, equity_curve: List[float]) -> float:
        """Calculate maximum drawdown"""
        if not equity_curve:
            return 0.0
        
        peak = equity_curve[0]
        max_dd = 0.0
        
        for value in equity_curve:
            if value > peak:
                peak = value
            
            dd = (peak - value) / peak * 100
            if dd > max_dd:
                max_dd = dd
        
        return max_dd
