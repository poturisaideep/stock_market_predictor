
import pytest
from unittest.mock import MagicMock, patch
import pandas as pd
import numpy as np
from scanner import RankingEngine
import config

@pytest.fixture
def mock_trader():
    return MagicMock()

@pytest.fixture
def scanner(mock_trader):
    return RankingEngine(mock_trader)

def test_calculate_indicators(scanner):
    # Create sample DataFrame
    dates = pd.date_range(start="2023-01-01", periods=250)
    df = pd.DataFrame({
        "Open": np.linspace(100, 150, 250),
        "High": np.linspace(102, 152, 250),
        "Low": np.linspace(98, 148, 250),
        "Close": np.linspace(101, 151, 250),
        "Volume": np.random.randint(1000, 5000, 250)
    }, index=dates)
    
    result = scanner.calculate_indicators(df)
    
    assert "SMA_200" in result.columns
    assert "RSI" in result.columns
    assert "ATR" in result.columns
    assert "Vol_Quality" in result.columns
    
    # Check RSI calculation (should be 100 for this perfect uptrend)
    assert result.iloc[-1]["RSI"] > 90 # Constant uptrend

def test_composite_score(scanner):
    # Mock DF with strong indicators
    df = pd.DataFrame({
        "Close": [110], "SMA_200": [100], "Ret_3M": [0.2],
        "RSI": [60], "Volume_Ratio": [2.5], "Vol_Quality": [0.01],
        "ATR": [2]
    })
    
    # Universe returns (for momentum percentile)
    univ_ret = [0.1, 0.15, 0.25] # 0.2 is median
    
    # We expect a high score
    score, breakdown = scanner.calculate_composite_score("TEST", df, univ_ret)
    
    # Logic check:
    # Trend: >10% above SMA200 -> 100 * 0.3 = 30
    # Momentum: 0.2 is > 0.15 (median) -> maybe 66th percentile? -> ~20
    # RSI: 60 (sweet spot) -> 100 * 0.15 = 15
    # Volume: 2.5 (>2) -> 100 * 0.15 = 15
    # Vol Qual: 0.01 (<0.02) -> 100 * 0.1 = 10
    # Total roughly: 90+
    
    # Note: calculate_composite_score uses MTFAnalyzer if enabled in config.
    # We should probably mock config.MTF_ENABLED to False for simple legacy test, 
    # or ensure MTFAnalyzer works.
    
    # Let's force legacy scoring for this unit test to isolate logic
    with patch('config.MTF_ENABLED', False):
         score, _ = scanner.calculate_composite_score("TEST", df, univ_ret)
         assert score > 80

def test_fetch_stock_data_success(scanner):
    # Mock trader response
    mock_response = {
        "status": True,
        "data": [
            ["2023-01-01T09:15:00+05:30", 100, 105, 95, 102, 1000]
        ]
    }
    scanner.trader.smart_api.getCandleData.return_value = mock_response
    scanner.trader._get_symbol_token.return_value = "1234"
    
    df = scanner.fetch_stock_data("TEST.NS")
    
    assert df is not None
    assert len(df) == 1
    assert df.iloc[0]["Close"] == 102

def test_fetch_stock_data_failure(scanner):
    scanner.trader.smart_api.getCandleData.return_value = {"status": False}
    scanner.trader._get_symbol_token.return_value = "1234"
    
    df = scanner.fetch_stock_data("FAIL.NS")
    assert df is None
