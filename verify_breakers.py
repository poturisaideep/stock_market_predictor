"""
Verification Script - Portfolio Circuit Breakers
Mocks trade history and index moves to test safety triggers.
"""

import time
import pandas as pd
from datetime import datetime, timedelta
from circuit_breakers import BreakerManager
from database import db
import config

class MockTrader:
    def get_positions(self): return []
    def get_funds(self): return {'availablecash': 100000}

def test_breakers():
    print("🧪 Starting Portfolio Circuit Breaker Verification...\n")
    trader = MockTrader()
    manager = BreakerManager(trader)

    # Clean start
    db.set_system_state("cooldown_until", "")
    db.set_system_state("market_state", "NORMAL")

    # 1. Test Trade Frequency (Daily)
    print("1. Testing Daily Frequency Limit...")
    # Mock some trades in DB
    for i in range(10):
        db.log_trade({
            "symbol": f"TEST{i}",
            "entry_date": datetime.now().strftime("%Y-%m-%d"),
            "exit_date": datetime.now().strftime("%Y-%m-%d"),
            "pnl": 100.0,
            "quantity": 10,
            "entry_price": 100,
            "exit_price": 110,
            "reason": "Test Trade"
        })
    
    is_allowed, reason, _ = manager.check_all_breakers(0)
    print(f"   Result: Allowed={is_allowed}, Reason='{reason}' - {'PASS' if not is_allowed and 'Daily' in reason else 'FAIL'}")

    # 2. Test Consecutive Losses
    print("\n2. Testing Consecutive Losses...")
    # Clear and add 3 losses
    with db._get_connection() as conn:
        conn.execute("DELETE FROM trades")
        conn.commit()
        
    for i in range(3):
        db.log_trade({
            "symbol": f"LOSS{i}",
            "entry_date": "2026-02-01",
            "exit_date": datetime.now().strftime("%Y-%m-%d"),
            "pnl": -100.0, # Loss
            "quantity": 10,
            "entry_price": 100,
            "exit_price": 90,
            "reason": "Test Loss"
        })
    
    # We need to clear frequency blocker for this test to reach loss check
    config.MAX_DAILY_TRADES = 100
    
    is_allowed, reason, _ = manager.check_all_breakers(0)
    print(f"   Result: Allowed={is_allowed}, Reason='{reason}' - {'PASS' if not is_allowed and 'Consecutive Losses' in reason else 'FAIL'}")

    # 3. Test Market Crash (Mocking Nifty 500)^
    print("\n3. Testing Market Crash Detector...")
    # Reset cooldown and clear trades
    db.set_system_state("cooldown_until", "")
    with db._get_connection() as conn:
        conn.execute("DELETE FROM trades")
        conn.commit()
    
    # Mock market state and prevent re-calculation
    db.set_system_state("market_state", "EMERGENCY")
    manager.last_crash_check = time.time() # This prevents the internal yfinance call
    
    is_allowed, reason, _ = manager.check_all_breakers(0)
    print(f"   Result: Allowed={is_allowed}, Reason='{reason}' - {'PASS' if 'EMERGENCY' in reason else 'FAIL'}")

    # Reset
    db.set_system_state("cooldown_until", "")
    db.set_system_state("market_state", "NORMAL")
    config.MAX_DAILY_TRADES = 5

if __name__ == "__main__":
    test_breakers()
