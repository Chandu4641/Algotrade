"""
Algo Trading Bot - Main Entry Point
====================================
Run script for the NSE/BSE automated trading bot

Usage:
    python -m algo_trading_bot                    # Run with defaults
    python -m algo_trading_bot --live              # Run in live mode
    python -m algo_trading_bot --broker upstox     # Use specific broker
    python -m algo_trading_bot --capital 500000    # Set custom capital

Environment Variables:
    ZERODHA_API_KEY        - Zerodha API Key
    ZERODHA_API_SECRET     - Zerodha API Secret
    ZERODHA_TOTP_SECRET    - Zerodha TOTP Secret
    UPSTOX_API_KEY         - Upstox API Key
    UPSTOX_API_SECRET      - Upstox API Secret
    TELEGRAM_BOT_TOKEN     - Telegram Bot Token
    TELEGRAM_CHAT_ID       - Telegram Chat ID
"""

import sys
import argparse
import logging
from pathlib import Path

# Add current directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from bot import AlgoTradingBot
from utils.logger import setup_logging
from config import LOGS_DIR


def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="NSE/BSE Automated Algo Trading Bot"
    )
    
    parser.add_argument(
        "--mode",
        choices=["paper", "live"],
        default="paper",
        help="Trading mode: paper (simulation) or live"
    )
    
    parser.add_argument(
        "--broker",
        choices=["zerodha", "upstox", "alice_blue"],
        default="zerodha",
        help="Broker to use"
    )
    
    parser.add_argument(
        "--capital",
        type=float,
        default=100000,
        help="Initial capital in INR (default: 100000)"
    )
    
    parser.add_argument(
        "--max-loss",
        type=float,
        default=40.0,
        help="Maximum daily loss percentage (default: 40)"
    )
    
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging level"
    )
    
    parser.add_argument(
        "--stocks",
        nargs="+",
        help="List of stock symbols to trade"
    )
    
    return parser.parse_args()


def main():
    """Main entry point"""
    args = parse_arguments()
    
    # Setup logging
    logger = setup_logging(
        log_level=args.log_level,
        log_dir=LOGS_DIR
    )
    
    logger.info("=" * 50)
    logger.info("  NSE/BSE ALGO TRADING BOT")
    logger.info("=" * 50)
    logger.info(f"Mode:         {args.mode.upper()}")
    logger.info(f"Broker:       {args.broker}")
    logger.info(f"Capital:      Rs.{args.capital:,.2f}")
    logger.info(f"Max Loss:     {args.max_loss}%")
    logger.info("=" * 50)
    
    # Create config overrides
    config_overrides = {
        "broker": args.broker,
        "capital": args.capital,
        "max_loss": args.max_loss,
    }
    
    if args.stocks:
        config_overrides["stocks"] = args.stocks
    
    # Create and start the bot
    bot = AlgoTradingBot(
        broker_name=args.broker,
        trading_mode=args.mode,
        config_override=config_overrides
    )
    
    try:
        # Start the bot
        bot.start()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
    finally:
        # Ensure clean shutdown
        if bot.is_running:
            bot.stop()
        
        logger.info("Bot shutdown complete")


if __name__ == "__main__":
    main()
