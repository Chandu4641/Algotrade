"""
Web Dashboard Server
====================
Simple web interface for the Algo Trading Bot
Supports both live bot and test simulator modes
"""

from flask import Flask, jsonify, render_template_string
import threading
import time
import os

app = Flask(__name__)

# Global state (updated by bot)
dashboard_data = {
    "is_running": False,
    "mode": "paper",
    "capital": 100000.0,
    "daily_pnl": 0.0,
    "positions": [],
    "trades": [],
    "market_status": "Market closed (Weekend)",
    "last_update": ""
}

# Test simulator reference
_test_simulator = None

def set_test_simulator(simulator):
    """Set the test simulator for dashboard"""
    global _test_simulator
    _test_simulator = simulator

def update_dashboard(data):
    """Update dashboard data - called by bot"""
    global dashboard_data
    dashboard_data.update(data)

def get_dashboard_data():
    """Get dashboard data - checks for test simulator first"""
    global dashboard_data, _test_simulator
    
    # If test simulator is running, use its data
    if _test_simulator and _test_simulator.is_running:
        return _test_simulator.get_dashboard_data()
    
    return dashboard_data

app.jinja_env.globals.update(dashboard_data=lambda: get_dashboard_data())

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Algo Trading Bot Dashboard</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
            min-height: 100vh;
            color: #fff;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }
        
        header {
            background: rgba(255,255,255,0.1);
            backdrop-filter: blur(10px);
            padding: 20px 30px;
            border-radius: 15px;
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        h1 {
            font-size: 24px;
            background: linear-gradient(90deg, #00d4ff, #7b2ff7);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        
        .status-badge {
            padding: 8px 16px;
            border-radius: 20px;
            font-size: 14px;
            font-weight: bold;
        }
        
        .status-running {
            background: #00c853;
            color: #fff;
        }
        
        .status-stopped {
            background: #ff1744;
            color: #fff;
        }
        
        .grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-bottom: 20px;
        }
        
        .card {
            background: rgba(255,255,255,0.05);
            backdrop-filter: blur(10px);
            border-radius: 15px;
            padding: 25px;
            border: 1px solid rgba(255,255,255,0.1);
        }
        
        .card h2 {
            font-size: 16px;
            color: #888;
            margin-bottom: 15px;
            text-transform: uppercase;
            letter-spacing: 1px;
        }
        
        .big-number {
            font-size: 36px;
            font-weight: bold;
        }
        
        .pnl-positive {
            color: #00e676;
        }
        
        .pnl-negative {
            color: #ff1744;
        }
        
        .positions-table {
            width: 100%;
            border-collapse: collapse;
        }
        
        .positions-table th,
        .positions-table td {
            padding: 12px;
            text-align: left;
            border-bottom: 1px solid rgba(255,255,255,0.1);
        }
        
        .positions-table th {
            color: #888;
            font-weight: 500;
            font-size: 12px;
            text-transform: uppercase;
        }
        
        .trade-item {
            padding: 15px;
            margin-bottom: 10px;
            background: rgba(255,255,255,0.05);
            border-radius: 10px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        
        .trade-buy {
            border-left: 4px solid #00e676;
        }
        
        .trade-sell {
            border-left: 4px solid #ff1744;
        }
        
        .btn {
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            font-weight: bold;
            transition: all 0.3s;
        }
        
        .btn-primary {
            background: linear-gradient(90deg, #00d4ff, #7b2ff7);
            color: #fff;
        }
        
        .btn-danger {
            background: #ff1744;
            color: #fff;
        }
        
        .market-status {
            display: inline-block;
            padding: 10px 20px;
            border-radius: 10px;
            font-weight: bold;
        }
        
        .market-open {
            background: rgba(0,230,118,0.2);
            color: #00e676;
        }
        
        .market-closed {
            background: rgba(255,23,68,0.2);
            color: #ff1744;
        }
        
        .footer {
            text-align: center;
            padding: 20px;
            color: #666;
            font-size: 12px;
        }
        
        .loading {
            text-align: center;
            padding: 40px;
            color: #888;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .live-indicator {
            display: inline-block;
            width: 10px;
            height: 10px;
            background: #00e676;
            border-radius: 50%;
            animation: pulse 2s infinite;
            margin-right: 10px;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1><span class="live-indicator"></span>Algo Trading Bot</h1>
                <p style="color: #888; margin-top: 5px;">Real-time Trading Dashboard</p>
            </div>
            <div>
                <span id="statusBadge" class="status-badge status-stopped">STOPPED</span>
            </div>
        </header>
        
        <div class="grid">
            <div class="card">
                <h2>Current Capital</h2>
                <div class="big-number" id="capital">Rs.100,000.00</div>
            </div>
            
            <div class="card">
                <h2>Daily P&L</h2>
                <div class="big-number" id="dailyPnl">Rs.0.00</div>
            </div>
            
            <div class="card">
                <h2>Open Positions</h2>
                <div class="big-number" id="openPositions">0</div>
            </div>
            
            <div class="card">
                <h2>Today's Trades</h2>
                <div class="big-number" id="todayTrades">0</div>
            </div>
        </div>
        
        <div class="grid">
            <div class="card">
                <h2>Market Status</h2>
                <div id="marketStatus" class="market-status market-closed">Market closed (Weekend)</div>
            </div>
            
            <div class="card">
                <h2>Trading Mode</h2>
                <div class="big-number" style="font-size: 24px;" id="tradingMode">PAPER</div>
            </div>
        </div>
        
        <div class="grid">
            <div class="card">
                <h2>Open Positions</h2>
                <div id="positionsList">
                    <p style="color: #666;">No open positions</p>
                </div>
            </div>
            
            <div class="card">
                <h2>Recent Trades</h2>
                <div id="tradesList">
                    <p style="color: #666;">No trades yet</p>
                </div>
            </div>
        </div>
        
        <div class="footer">
            Last updated: <span id="lastUpdate">-</span>
        </div>
    </div>
    
    <script>
        function updateDashboard() {
            fetch('/api/dashboard')
                .then(response => response.json())
                .then(data => {
                    // Update Capital
                    document.getElementById('capital').textContent = 'Rs.' + data.capital.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                    
                    // Update P&L
                    const pnlElement = document.getElementById('dailyPnl');
                    pnlElement.textContent = 'Rs.' + data.daily_pnl.toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2});
                    pnlElement.className = 'big-number ' + (data.daily_pnl >= 0 ? 'pnl-positive' : 'pnl-negative');
                    
                    // Update Positions
                    document.getElementById('openPositions').textContent = data.positions.length;
                    document.getElementById('todayTrades').textContent = data.trades.length;
                    
                    // Update Market Status
                    const marketElement = document.getElementById('marketStatus');
                    marketElement.textContent = data.market_status;
                    if (data.market_status.includes('open')) {
                        marketElement.className = 'market-status market-open';
                    } else {
                        marketElement.className = 'market-status market-closed';
                    }
                    
                    // Update Mode
                    document.getElementById('tradingMode').textContent = data.mode.toUpperCase();
                    
                    // Update Status Badge
                    const statusBadge = document.getElementById('statusBadge');
                    statusBadge.textContent = data.is_running ? 'RUNNING' : 'STOPPED';
                    statusBadge.className = 'status-badge ' + (data.is_running ? 'status-running' : 'status-stopped');
                    
                    // Update Last Update
                    document.getElementById('lastUpdate').textContent = data.last_update;
                    
                    // Update Positions List
                    const positionsList = document.getElementById('positionsList');
                    if (data.positions.length === 0) {
                        positionsList.innerHTML = '<p style="color: #666;">No open positions</p>';
                    } else {
                        let html = '<table class="positions-table"><thead><tr><th>Symbol</th><th>Qty</th><th>Entry</th><th>Current</th><th>P&L</th></tr></thead><tbody>';
                        data.positions.forEach(pos => {
                            const pnl = (pos.current_price - pos.entry_price) * pos.quantity;
                            const pnlClass = pnl >= 0 ? 'pnl-positive' : 'pnl-negative';
                            html += '<tr><td>' + pos.symbol + '</td><td>' + pos.quantity + '</td><td>Rs.' + pos.entry_price.toFixed(2) + '</td><td>Rs.' + pos.current_price.toFixed(2) + '</td><td class="' + pnlClass + '">Rs.' + pnl.toFixed(2) + '</td></tr>';
                        });
                        html += '</tbody></table>';
                        positionsList.innerHTML = html;
                    }
                    
                    // Update Trades List
                    const tradesList = document.getElementById('tradesList');
                    if (data.trades.length === 0) {
                        tradesList.innerHTML = '<p style="color: #666;">No trades yet</p>';
                    } else {
                        let html = '';
                        data.trades.slice(0, 10).forEach(trade => {
                            const tradeClass = trade.signal === 'BUY' ? 'trade-buy' : 'trade-sell';
                            const pnlClass = trade.pnl >= 0 ? 'pnl-positive' : 'pnl-negative';
                            html += '<div class="trade-item ' + tradeClass + '"><div><strong>' + trade.signal + '</strong> ' + trade.quantity + ' ' + trade.symbol + ' @ Rs.' + trade.entry_price.toFixed(2) + '</div><div class="' + pnlClass + '">Rs.' + trade.pnl.toFixed(2) + '</div></div>';
                        });
                        tradesList.innerHTML = html;
                    }
                })
                .catch(error => console.error('Error:', error));
        }
        
        // Update every 5 seconds
        setInterval(updateDashboard, 5000);
        updateDashboard();
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/dashboard')
def api_dashboard():
    return jsonify(get_dashboard_data())

@app.route('/api/update', methods=['POST'])
def api_update():
    from flask import request
    data = request.json
    global dashboard_data
    dashboard_data.update(data)
    return jsonify({"status": "success"})

def run_dashboard(port=5000):
    app.run(host='0.0.0.0', port=port, debug=False)

def start_dashboard_server(port=5000):
    """Start the dashboard in a separate thread"""
    thread = threading.Thread(target=run_dashboard, args=(port,), daemon=True)
    thread.start()
    return f"http://localhost:{port}"

if __name__ == '__main__':
    print("Starting Dashboard Server...")
    print("Open http://localhost:5000 in your browser")
    run_dashboard()