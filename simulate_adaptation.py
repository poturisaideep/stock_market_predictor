"""
Simulation Script - Adaptive Parameter Adjustment
Mocks trade history to trigger parameter changes and verifies the logic.
"""

from database import db
from adaptive_params import AdaptiveEngine
import config
from datetime import datetime, timedelta

def simulate_adaptation():
    print("🧪 Starting Adaptive Parameter Simulation...")
    
    # 1. Clear existing trades and mock poor performance
    print("\n1. Injecting mock trades (Low Win Rate, Long Holding Time)...")
    with db._get_connection() as conn:
        conn.execute("DELETE FROM trades")
        conn.execute("DELETE FROM parameter_history")
        conn.commit()

    # Inject 35 trades (above min threshold of 30)
    # Give it a 30% win rate and 25 day avg holding time
    base_date = datetime.now() - timedelta(days=60)
    for i in range(35):
        is_win = i % 3 == 0 # ~33% win rate
        entry_date = (base_date + timedelta(days=i)).strftime("%Y-%m-%d")
        exit_date = (base_date + timedelta(days=i + 25)).strftime("%Y-%m-%d") # 25 days hold
        pnl = 500.0 if is_win else -1000.0
        
        db.log_trade({
            "symbol": f"MOCK{i}",
            "entry_date": entry_date,
            "exit_date": exit_date,
            "entry_price": 100,
            "exit_price": 105 if is_win else 90,
            "quantity": 10,
            "pnl": pnl,
            "reason": "Simulated Trade"
        })

    # 2. Run Adaptation Review
    print("\n2. Running Adaptive Review...")
    # Note: We need a mock trader object
    class MockTrader:
        def __init__(self): pass
    
    # Force a Sunday for the test (or just call the engine directly)
    result = AdaptiveEngine.review_and_adjust(MockTrader())
    
    # 3. Verify Results
    print(f"\n3. Analysis Result: {result['status']}")
    if result['status'] == 'applied':
        print("\n✅ Parameters Adjusted Successfully!")
        for c in result['changes']:
            print(f"   - {c['param']}: {c['old']} -> {c['new']} (Reason: {c['reason']})")
    
    # Check DB audit trail
    with db._get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM parameter_history")
        history = cursor.fetchall()
        print(f"\nAudit Trail: {len(history)} entries found in DB.")

if __name__ == "__main__":
    simulate_adaptation()
