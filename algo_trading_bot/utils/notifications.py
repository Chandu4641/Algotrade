"""
Notification Manager
====================
Handles alerts and notifications for trading events
"""

import logging
from typing import Optional, List
from datetime import datetime
from dataclasses import dataclass
import sys
from pathlib import Path

# Handle imports for script vs module
if __name__ == '__main__' or '.utils.' not in __name__:
    sys.path.insert(0, str(Path(__file__).parent.parent))
    from config import NotificationConfig
else:
    from ..config import NotificationConfig


@dataclass
class Notification:
    """Notification message"""
    title: str
    message: str
    level: str  # INFO, WARNING, ERROR, CRITICAL
    timestamp: datetime = None
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = datetime.now()


class NotificationManager:
    """
    Manages notifications for trading events
    Supports: Console, Telegram, Email
    """
    
    def __init__(self, config: NotificationConfig = None):
        self.config = config or NotificationConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
        
    def send(self, title: str, message: str, level: str = "INFO"):
        """
        Send notification through all enabled channels
        
        Args:
            title: Notification title
            message: Notification message
            level: Priority level
        """
        if not self.config.ENABLE_NOTIFICATIONS:
            return
            
        notification = Notification(title=title, message=message, level=level)
        
        # Console notification
        if "console" in self.config.NOTIFICATION_METHODS:
            self._send_console(notification)
        
        # Telegram notification
        if "telegram" in self.config.NOTIFICATION_METHODS:
            self._send_telegram(notification)
        
        # Email notification
        if "email" in self.config.NOTIFICATION_METHODS and self.config.EMAIL_ENABLED:
            self._send_email(notification)
    
    def _send_console(self, notification: Notification):
        """Send notification to console"""
        level_icons = {
            "INFO": "[i]",
            "WARNING": "[!]",
            "ERROR": "[x]",
            "CRITICAL": "[CRITICAL]"
        }
        
        icon = level_icons.get(notification.level, "[*]")
        print(f"{icon} [{notification.level}] {notification.title}: {notification.message}")
    
    def _send_telegram(self, notification: Notification):
        """Send notification via Telegram"""
        if not self.config.TELEGRAM_BOT_TOKEN or not self.config.TELEGRAM_CHAT_ID:
            self.logger.warning("Telegram not configured")
            return
            
        try:
            import requests
            
            url = f"https://api.telegram.org/bot{self.config.TELEGRAM_BOT_TOKEN}/sendMessage"
            
            text = f"*{notification.title}*\n{notification.message}"
            
            data = {
                "chat_id": self.config.TELEGRAM_CHAT_ID,
                "text": text,
                "parse_mode": "Markdown"
            }
            
            response = requests.post(url, data=data, timeout=10)
            
            if response.status_code != 200:
                self.logger.error(f"Telegram send failed: {response.text}")
                
        except ImportError:
            self.logger.warning("requests library not installed for Telegram")
        except Exception as e:
            self.logger.error(f"Error sending Telegram notification: {e}")
    
    def _send_email(self, notification: Notification):
        """Send notification via Email"""
        if not self.config.EMAIL_USER or not self.config.EMAIL_PASSWORD:
            self.logger.warning("Email not configured")
            return
            
        try:
            import smtplib
            from email.mime.text import MIMEText
            from email.mime.multipart import MIMEMultipart
            
            msg = MIMEMultipart()
            msg["From"] = self.config.EMAIL_USER
            msg["To"] = self.config.EMAIL_TO
            msg["Subject"] = f"[Trading Bot] {notification.title}"
            
            body = f"""
{notification.title}
{'=' * len(notification.title)}

Level: {notification.level}
Time: {notification.timestamp.strftime('%Y-%m-%d %H:%M:%S')}

Message:
{notification.message}
"""
            
            msg.attach(MIMEText(body, "plain"))
            
            with smtplib.SMTP(self.config.EMAIL_SMTP, self.config.EMAIL_PORT) as server:
                server.starttls()
                server.login(self.config.EMAIL_USER, self.config.EMAIL_PASSWORD)
                server.send_message(msg)
                
            self.logger.info(f"Email sent: {notification.title}")
                
        except Exception as e:
            self.logger.error(f"Error sending email: {e}")
    
    # Convenience methods
    def notify_trade(self, symbol: str, action: str, quantity: int, 
                    price: float, pnl: float = None):
        """Notify about a trade"""
        message = f"{action} {quantity} {symbol} @ ₹{price:.2f}"
        if pnl is not None:
            message += f"\nP&L: ₹{pnl:.2f}"
            
        self.send(f"Trade Executed: {symbol}", message, "INFO")
    
    def notify_error(self, error_message: str):
        """Notify about an error"""
        self.send("Trading Error", error_message, "ERROR")
    
    def notify_loss_threshold(self, current_loss: float, threshold: float):
        """Notify when loss threshold is reached"""
        message = f"Current loss: ₹{current_loss:.2f}\nThreshold: ₹{threshold:.2f}"
        self.send("Loss Threshold Alert", message, "WARNING")
    
    def notify_profit_target(self, current_profit: float):
        """Notify when profit target is reached"""
        message = f"Current profit: ₹{current_profit:.2f}\nProfit target achieved!"
        self.send("Profit Target Reached", message, "INFO")
    
    def notify_market_close(self, positions_closed: int):
        """Notify about market close square-off"""
        message = f"Market closing - {positions_closed} positions squared off"
        self.send("Market Close", message, "INFO")
    
    def notify_startup(self):
        """Notify about bot startup"""
        self.send("Trading Bot Started", "Algo trading bot is now running", "INFO")
    
    def notify_shutdown(self):
        """Notify about bot shutdown"""
        self.send("Trading Bot Stopped", "Algo trading bot has been stopped", "INFO")
