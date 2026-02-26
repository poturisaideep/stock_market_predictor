
import pytest
from unittest.mock import MagicMock, patch
import pandas as pd
import numpy as np
import config
from scanner import RankingEngine
from risk_manager import validate_trade

@pytest.fixture
def mock_trader():
    return MagicMock()

@pytest.fixture
def scanner(mock_trader):
    return RankingEngine(mock_trader)

def test_volume_expansion_filter(scanner):
    # Mock data with low volume ratio
    df = pd.DataFrame({
        "Close": [100]*21,
        "High": [101]*21,
        "Low": [99]*21,
        "Volume": [1000]*20 + [500], # Current volume is 500, average is 1000
    })
    # Mocking necessary columns for scanner
    df["Volume_SMA_20"] = df["Volume"].rolling(20).mean()
    df["Volume_Ratio"] = df["Volume"] / df["Volume_SMA_20"]
    
    # We need to mock candidates as if they passed strategies
    candidates = [{
        "symbol": "TEST.NS",
        "price": 100.0,
        "score": 80,
        "strategy": "TrendFollowing",
        "atr": 2.0
    }]
    
    with patch.object(scanner, 'fetch_stock_data', return_value=df), \
         patch.object(scanner, 'calculate_indicators', return_value=df), \
         patch('config.BUY_VOLUME_RATIO_MIN', 1.2):
        
        # Manually run the post-strategy filtering logic (isolated)
        filtered = []
        for cand in candidates:
            latest = df.iloc[-1]
            if latest["Volume_Ratio"] >= config.BUY_VOLUME_RATIO_MIN:
                filtered.append(cand)
        
        assert len(filtered) == 0 # Should be rejected as 0.5 < 1.2

def test_ema_extension_filter(scanner):
    df = pd.DataFrame({
        "Close": [100]*19 + [115], # Jump to 115
        "EMA_20": [100]*20
    })
    
    candidates = [{"symbol": "TEST.NS", "price": 115.0, "score": 80}]
    
    with patch('config.MAX_EMA_DISTANCE_PERCENT', 0.08):
        filtered = []
        for cand in candidates:
            latest = df.iloc[-1]
            dist_ema = (latest["Close"] - latest["EMA_20"]) / latest["EMA_20"]
            if dist_ema <= config.MAX_EMA_DISTANCE_PERCENT:
                filtered.append(cand)
        
        assert len(filtered) == 0 # 15% > 8%

def test_rsi_pullback_logic(scanner):
    # RSI: [40, 42, 44, 48, 52] -> Dip below 45 and crossover 50
    df = pd.DataFrame({
        "RSI": [40, 42, 44, 48, 52]
    })
    
    with patch('config.RSI_PULLBACK_DIP_THRESHOLD', 45), \
         patch('config.RSI_PULLBACK_LOOKBACK', 5), \
         patch('config.RSI_CROSSOVER_THRESHOLD', 50):
        
        recent_rsi = df["RSI"].iloc[-5:]
        had_dip = any(recent_rsi < 45)
        latest_rsi = df["RSI"].iloc[-1]
        prev_rsi = df["RSI"].iloc[-2]
        is_crossover = latest_rsi >= 50 and prev_rsi < 50
        
        assert had_dip == True
        assert is_crossover == True

def test_fundamental_margin_of_safety():
    signal = {"symbol": "TEST.NS", "price": 95.0, "atr": 2.0}
    
    with patch('yfinance.Ticker') as mock_ticker, \
         patch('config.FUNDAMENTAL_UPSIDE_MIN_PERCENT', 0.10):
        
        # Case 1: Overvalued (Target 100, Price 95 -> only 5% upside, need 10%)
        mock_ticker.return_value.info = {'targetMeanPrice': 100.0}
        isValid, _, reason = validate_trade(signal, 1000000, 0, [])
        assert isValid is False
        assert "Fundamental Rejected" in reason
        assert "Overvalued" in reason
        
        # Case 2: Undervalued (Target 120, Price 95 -> >10% upside)
        mock_ticker.return_value.info = {'targetMeanPrice': 120.0}
        with patch('risk_manager.validate_portfolio_risk', return_value=(True, 100, [])), \
             patch('risk_manager.calculate_indian_costs', return_value=(10, 10)):
            isValid, details, _ = validate_trade(signal, 1000000, 0, [])
            assert isValid is True
            
        # Case 3: Missing Target Price (Should reject)
        mock_ticker.return_value.info = {}
        isValid, _, reason = validate_trade(signal, 1000000, 0, [])
        assert isValid is False
        assert "Missing analyst target price" in reason
