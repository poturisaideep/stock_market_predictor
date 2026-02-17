from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class BreakoutStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Breakout")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 21:
            return None
            
        current = df.iloc[-1]
        
        # 1. Identify Resistance (20-day High)
        # Verify if current close broke the previous 20-day high
        prev_20_high = df['High'].iloc[-21:-1].max()
        
        is_breakout = current['Close'] > prev_20_high
        
        # 2. Volume Confirmation
        avg_vol = df['Volume'].iloc[-21:-1].mean()
        vol_surge = current['Volume'] > (1.5 * avg_vol)
        
        if is_breakout and vol_surge:
            # 3. Avoid buying extended moves (RSI check)
            if current['RSI'] < 75:
                # Target based on breakout range
                range_height = prev_20_high - df['Low'].iloc[-21:-1].min()
                
                return {
                    "signal": "BUY",
                    "confidence": 0.85,
                    "stop_loss": prev_20_high * 0.98, # Previous resistance becomes support
                    "target": current['Close'] + range_height,
                    "reason": f"20-Day Breakout with Volume ({current['Volume']:.0f})"
                }
                
        return None
