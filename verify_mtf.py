"""
Verification Script - Multi-Timeframe Analysis
Tests the scoring logic for Weekly, 4-Hour, and Daily timeframes.
"""

import pandas as pd
from mtf_analysis import MTFAnalyzer
from scanner import RankingEngine
import config

class MockTrader:
    def _get_symbol_token(self, s): return "123"
    class MockSmartApi:
        def getCandleData(self, p): return {"status": True, "data": []}
    smart_api = MockSmartApi()

def verify_mtf():
    print("⏳ Starting Multi-Timeframe Verification (Real Data Fetch)...")
    
    # Use a well-known stock for testing (SBIN is currently in bull trend)
    symbol = "SBIN.NS"
    
    # 1. Test Data Fetching & Scoring
    print(f"\n1. Analyzing {symbol}...")
    
    # Fetch some dummy daily data to pass to analyzer (or it can fetch its own if we refactor)
    # For now calculate_daily_score uses the df passed from scanner.
    import yfinance as yf
    daily_df = yf.download(symbol, period="1y", interval="1d", progress=False)
    
    if daily_df.empty:
        print("❌ Failed to fetch test data.")
        return

    score, breakdown = MTFAnalyzer.get_composite_score(symbol, daily_df)
    
    print(f"\n📊 Result for {symbol}:")
    print(f"   Total Score: {score:.2f} / 100")
    print(f"   Breakdown:")
    print(f"     - Weekly (40pt): {breakdown['weekly']:.2f}")
    print(f"     - 4-Hour (30pt): {breakdown['h4']:.2f}")
    print(f"     - Daily  (30pt): {breakdown['daily']:.2f}")
    
    # 2. Score threshold check
    is_valid = score >= config.MTF_MIN_SCORE
    print(f"\n🎯 Signal Candidate: {'✅ YES' if is_valid else '❌ NO'} (Threshold: {config.MTF_MIN_SCORE})")

    if score > 0:
        print("\n✅ Verification SUCCESS: MTF Scoring engine is active and returning values.")
    else:
        print("\n⚠️ Verification WARNING: Score is 0. Check if stock is in a downtrend or if data fetch failed.")

if __name__ == "__main__":
    verify_mtf()
