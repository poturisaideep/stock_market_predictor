
import pytest
import threading
import time
from database import DatabaseManager

TEST_DB = "tests/test_stress.db"

@pytest.fixture
def db():
    # Fresh DB for stress test
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    return DatabaseManager(TEST_DB)

import os

from datetime import datetime

def test_concurrent_database_writes(db):
    """Simulate 50 threads trying to log trades simultaneously"""
    
    today = datetime.now().strftime("%Y-%m-%d")

    def log_trade(idx):
        try:
            db.log_trade({
                "symbol": f"STRESS_{idx}.NS",
                "entry_date": today,
                "entry_price": 100,
                "exit_date": today,
                "exit_price": 110,
                "quantity": 10,
                "pnl": 100,
                "reason": "Stress Test"
            })
        except Exception as e:
            print(f"Thread {idx} failed: {e}")

    threads = []
    for i in range(50):
        t = threading.Thread(target=log_trade, args=(i,))
        threads.append(t)
        t.start()
    
    for t in threads:
        t.join()
        
    # Verify all 50 trades logged
    count = db.get_trade_count_since(100)
    assert count == 50

def test_rapid_state_updates(db):
    """Simulate rapid circuit breaker state toggling"""
    
    for i in range(100):
        state = "CRASH" if i % 2 == 0 else "NORMAL"
        db.set_system_state("market_state", state)
        
    final_state = db.get_system_state("market_state")
    assert final_state == "NORMAL" # Last one (99) is odd -> NORMAL
