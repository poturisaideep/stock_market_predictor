
import pytest
import os
import sqlite3
from database import DatabaseManager

TEST_DB = "tests/test_trading.db"

@pytest.fixture
def db():
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    db_mgr = DatabaseManager(TEST_DB)
    yield db_mgr
    # Cleanup
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

def test_upsert_position(db):
    pos = {
        "symbol": "TEST.NS", "entry_price": 100, "entry_date": "2023-01-01",
        "quantity": 10, "peak_price": 110, "current_atr": 2, "stop_loss": 95,
        "sector": "Tech", "beta": 1.2
    }
    
    # 1. Insert
    db.upsert_position(pos)
    active = db.get_active_positions()
    assert len(active) == 1
    assert active[0]['symbol'] == "TEST.NS"
    assert active[0]['peak_price'] == 110
    
    # 2. Update (new peak)
    pos['peak_price'] = 120
    db.upsert_position(pos)
    active = db.get_active_positions()
    assert len(active) == 1
    assert active[0]['peak_price'] == 120

def test_paper_trading_persistence(db):
    # Balance
    db.set_paper_balance(50000)
    assert db.get_paper_balance() == 50000
    
    # Position
    pos = {
        "symbol": "PAPER.NS", "entry_date": "2023-01-01", 
        "entry_price": 50, "quantity": 100, "current_price": 55
    }
    db.set_paper_position(pos)
    
    saved_pos = db.get_paper_positions()
    assert len(saved_pos) == 1
    assert saved_pos[0]['symbol'] == "PAPER.NS"
    
    # Remove
    db.remove_paper_position("PAPER.NS")
    assert len(db.get_paper_positions()) == 0

def test_circuit_breaker_state(db):
    # Set state
    db.set_system_state("market_state", "CRASH")
    state = db.get_system_state("market_state")
    assert state == "CRASH"
    
    # Default value
    assert db.get_system_state("unknown_key", "DEFAULT") == "DEFAULT"
