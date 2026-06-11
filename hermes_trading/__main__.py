"""
Hermes Trading Bot - Main entry point.
Uses ccxt for Kraken exchange, technical analysis for signals, and peewee for state.
"""

import os
import sys

# Ensure the package root is on the path when running as a script
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hermes_trading.bot import main
import asyncio

if __name__ == "__main__":
    asyncio.run(main())
