"""
Verification Script - Multi-Level Exit System
Mocks position and price data to test all exit triggers.
"""

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
from enhanced_stops import ExitEngine
import stop_loss_config as sl_cfg

def generate_mock_df(current_price=100.0, trend='flat'):
    dates = [datetime.now() - timedelta(days=i) for i in range(30, 0, -1)]
    
    if trend == 'flat':
        prices = [current_price] * 30
    elif trend == 'up':
        prices = [current_price - (30-i)*2 for i in range(30)]
    elif trend == 'down':
        prices = [current_price + (30-i)*2 for i in range(30)]
    elif trend == 'volatile':
        prices = [current_price + np.random.normal(0, 5) for i in range(30)]
        
    df = pd.DataFrame({
        'Date': dates,
        'Open': prices,
        'High': [p + 2 for p in prices],
        'Low': [p - 2 for p in prices],
        'Close': prices,
        'Volume': [10000] * 30
    })
    
    # Simple ATR mock
    df['ATR'] = 5.0
    # Simple RSI mock
    df['RSI'] = 50.0
    
    return df

def test_exits():
    print("🧪 Starting Exit Engine Verification...\n")
    
    # 1. Test Volatility Stop (Make it the tightest)
    # Entry Feb 15 (2 days ago), no time decay. ATR 2.0. Peak 120. Vol Stop: 120 - 2.5*2 = 115.
    pos = {'symbol': 'TEST', 'entry_price': 100.0, 'peak_price': 120.0, 'entry_date': datetime.now().strftime("%Y-%m-%d")}
    df = generate_mock_df(118.0)
    df.loc[df.index[-1], 'ATR'] = 2.0
    stop, reason = ExitEngine.calculate_optimal_stop(pos, df)
    print(f"1. Volatility Test: Price 118, Vol Stop: {stop:.2f} ({reason}) - {'PASS' if reason == 'Volatility (ATR)' else 'FAIL'}")

    # 2. Test Support Stop (Make it tighter than others)
    # Entry now. Peak 110. ATR 10 (Vol stop 85). Swing Low 107 (Supp stop 105.93).
    # Entry 105, price 108 (+2.8%). No profit lock (target +7%).
    pos_supp = {'symbol': 'TEST', 'entry_price': 105.0, 'peak_price': 110.0, 'entry_date': datetime.now().strftime("%Y-%m-%d")}
    df_supp = generate_mock_df(108.0)
    df_supp.loc[15, 'Low'] = 107.0 # swing low
    df_supp.loc[df_supp.index[-1], 'ATR'] = 10.0
    stop, reason = ExitEngine.calculate_optimal_stop(pos_supp, df_supp)
    print(f"2. Support Test: Supp Stop: {stop:.2f} ({reason}) - {'PASS' if reason == 'Support (Swing Low)' else 'FAIL'}")

    # 3. Test Time Decay (Make it tighter than others)
    # Held 16 days. Base 100. Floor 112. Price 115. ATR 10 (Vol stop 90).
    pos_old = {'symbol': 'TEST', 'entry_price': 100.0, 'peak_price': 115.0, 'entry_date': (datetime.now() - timedelta(days=16)).strftime("%Y-%m-%d")}
    df_time = generate_mock_df(115.0)
    df_time.loc[df_time.index[-1], 'ATR'] = 10.0
    stop, reason = ExitEngine.calculate_optimal_stop(pos_old, df_time)
    print(f"3. Time-Decay Test: Stop: {stop:.2f} ({reason}) - {'PASS' if reason == 'Time-Decay' else 'FAIL'}")

    # 4. Test Partial Profit Lock
    # Price 108 (+8% from 100). ATR 10.
    pos_prof = {'symbol': 'TEST', 'entry_price': 100.0, 'peak_price': 108.0, 'entry_date': datetime.now().strftime("%Y-%m-%d")}
    df_prof = generate_mock_df(108.0)
    df_prof.loc[df_prof.index[-1], 'ATR'] = 10.0
    stop, reason = ExitEngine.calculate_optimal_stop(pos_prof, df_prof)
    print(f"4. Profit Lock Test: Stop: {stop:.2f} ({reason}) - {'PASS' if reason == 'Partial Profit Lock' else 'FAIL'}")

    # 5. Test Momentum Reversal (EMA)
    df_ema = generate_mock_df(100.0)
    df_ema['Close'] = [110, 110, 110, 100, 95, 90] * 5 # Force close below EMA
    stop, reason = ExitEngine.calculate_optimal_stop(pos, df_ema)
    print(f"5. Momentum Test: EMA Reversal. Stop Reason: {reason} - {'PASS' if 'Momentum Reversal' in reason else 'FAIL'}")

if __name__ == "__main__":
    test_exits()
