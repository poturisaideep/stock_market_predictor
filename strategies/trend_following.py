from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class TrendFollowingStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("TrendFollowing")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 200:
            return None
            
        current = df.iloc[-1]
        
        # 1. Trend Identification (Golden Cross / Alignment)
        is_uptrend = current['SMA_50'] > current['SMA_200']
        
        if not is_uptrend:
            return None
            
        # 2. Pullback Entry
        # Price is close to SMA 50 (within 2-3%) but above it
        dist_from_sma50 = (current['Close'] - current['SMA_50']) / current['SMA_50']
        
        if 0 < dist_from_sma50 <= 0.03:
            # 3. Confirmation (Bullish Candle or RSI not overbought)
            if current['RSI'] < 70:
                return {
                    "signal": "BUY",
                    "confidence": 0.8,
                    "stop_loss": current['SMA_50'] * 0.98,
                    "target": current['Close'] * 1.15, # 1:3 Risk Reward approx
                    "reason": "Trend Pullback to SMA 50"
                }
                
        return None
