"""
Utility Functions for Automated Swing Trading Bot
Market hours validation and helper functions
"""

from datetime import datetime, time
import pytz
import os
import requests
import pandas as pd
import config
from typing import List


def is_market_hours() -> bool:
    """
    Check if current time is within NSE market hours
    
    Market Hours: 09:15 AM - 03:30 PM IST, Monday-Friday
    
    Returns:
        True if market is currently open
    """
    # Get current time in IST
    ist = pytz.timezone('Asia/Kolkata')
    now = datetime.now(ist)
    
    # Check if it's a trading day (Monday-Friday)
    if now.weekday() not in config.TRADING_DAYS:
        return False
    
    # Check if current time is within market hours
    current_time = now.time()
    return config.MARKET_OPEN_TIME <= current_time <= config.MARKET_CLOSE_TIME


def get_market_status() -> str:
    """
    Get detailed market status message
    
    Returns:
        Human-readable market status
    """
    ist = pytz.timezone('Asia/Kolkata')
    now = datetime.now(ist)
    current_time = now.time()
    day_name = now.strftime('%A')
    
    if now.weekday() not in config.TRADING_DAYS:
        return f"❌ Market Closed - {day_name} (Weekend/Holiday)"
    
    if current_time < config.MARKET_OPEN_TIME:
        return f"⏰ Pre-Market - Opens at {config.MARKET_OPEN_TIME.strftime('%H:%M')}"
    elif current_time > config.MARKET_CLOSE_TIME:
        return f"🔒 After Market - Closed at {config.MARKET_CLOSE_TIME.strftime('%H:%M')}"
    else:
        return f"✅ Market Open - {day_name} {current_time.strftime('%H:%M')}"


def format_currency(amount: float) -> str:
    """
    Format amount as Indian currency
    
    Args:
        amount: Amount to format
        
    Returns:
        Formatted string (e.g., ₹10,000.00)
    """
    return f"₹{amount:,.2f}"


def format_percentage(value: float) -> str:
    """
    Format percentage with sign
    
    Args:
        value: Percentage value
        
    Returns:
        Formatted string (e.g., +5.25% or -2.50%)
    """
    sign = "+" if value >= 0 else ""
    return f"{sign}{value:.2f}%"


def get_user_confirmation(prompt: str = "Proceed? (y/n): ") -> bool:
    """
    Get user confirmation for an action
    
    Args:
        prompt: Confirmation prompt
        
    Returns:
        True if user confirms
    """
    while True:
        response = input(prompt).strip().lower()
        if response in ['y', 'yes']:
            return True
        elif response in ['n', 'no']:
            return False
        else:
            print("Please enter 'y' or 'n'")


def print_banner(title: str):
    """
    Print a formatted banner
    
    Args:
        title: Banner title
    """
    border = "=" * 60
    print(f"\n{border}")
    print(f"  {title}")
    print(f"{border}\n")


def print_portfolio_summary(capital: float, positions: list, starting_balance: float = None):
    """
    Print portfolio summary
    
    Args:
        capital: Available capital
        positions: List of open positions
        starting_balance: Starting balance for the day
    """
    print_banner("PORTFOLIO SUMMARY")
    
    print(f"💰 Available Capital: {format_currency(capital)}")
    print(f"📊 Open Positions: {len(positions)}/{config.MAX_CONCURRENT_TRADES}")
    
    if positions:
        print("\nPositions:")
        for i, pos in enumerate(positions, 1):
            pnl_pct = ((pos['current_price'] - pos['entry_price']) / pos['entry_price']) * 100
            print(f"  {i}. {pos['symbol']}: {pos['quantity']} @ {format_currency(pos['entry_price'])} "
                  f"(Current: {format_currency(pos['current_price'])}, P&L: {format_percentage(pnl_pct)})")
    
    if starting_balance:
        current_total = capital + sum(pos['quantity'] * pos['current_price'] for pos in positions)
        daily_pnl = ((current_total - starting_balance) / starting_balance) * 100
        print(f"\n📈 Daily P&L: {format_percentage(daily_pnl)}")
    
    print()


def print_signal_summary(buy_signals: list, sell_signals: list):
    """
    Print signal summary
    
    Args:
        buy_signals: List of buy signals
        sell_signals: List of sell signals
    """
    print_banner("SIGNAL SUMMARY")
    
    print(f"🎯 Buy Signals: {len(buy_signals)}")
    if buy_signals:
        for signal in buy_signals[:5]:  # Show top 5
            print(f"   • {signal['symbol']} @ {format_currency(signal['price'])} "
                  f"(RSI: {signal['rsi']:.1f}, Vol: {signal['volume_ratio']:.2f}x)")
        if len(buy_signals) > 5:
            print(f"   ... and {len(buy_signals) - 5} more")
    
    print(f"\n💰 Sell Signals: {len(sell_signals)}")
    if sell_signals:
        for signal in sell_signals:
            print(f"   • {signal['symbol']} - {signal['reason']}")
    
    print()
def fetch_nifty_symbols(index_name: str = "Nifty 500") -> List[str]:
    """
    Fetch the latest symbol list for a given NSE index.
    
    Args:
        index_name: Name of the index (e.g., 'Nifty 50', 'Nifty 100', 'Nifty 500')
        
    Returns:
        List of symbols with '.NS' suffix
    """
    urls = {
        "Nifty 50": "https://archives.nseindia.com/content/indices/ind_nifty50list.csv",
        "Nifty 100": "https://archives.nseindia.com/content/indices/ind_nifty100list.csv",
        "Nifty 200": "https://archives.nseindia.com/content/indices/ind_nifty200list.csv",
        "Nifty 500": "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
        "Nifty Midcap 100": "https://archives.nseindia.com/content/indices/ind_niftymidcap100list.csv",
        "Nifty Smallcap 100": "https://archives.nseindia.com/content/indices/ind_niftysmallcap100list.csv"
    }
    
    url = urls.get(index_name)
    if not url:
        print(f"⚠️ Index {index_name} not supported. Falling back to Nifty 500.")
        url = urls["Nifty 500"]
        
    try:
        # NSE often blocks direct requests, using a generic user-agent
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=15)
        response.raise_for_status()
        
        from io import StringIO
        df = pd.read_csv(StringIO(response.text))
        
        # Standard NSE CSV column is 'Symbol'
        if 'Symbol' in df.columns:
            symbols = [f"{s}.NS" for s in df['Symbol'].tolist()]
            return symbols
            
        return []
    except Exception as e:
        print(f"❌ Failed to fetch symbols for {index_name}: {e}")
        return []
