from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class VolumePriceStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("VolumePrice")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 3:
            return None
            
        current = df.iloc[-1]
        
        # 1. Price Action: Bullish Candle
        is_green = current['Close'] > current['Open']
        
        # 2. Volume Spike
        avg_vol = df['Volume'].iloc[-20:].mean()
        high_vol = current['Volume'] > (2.0 * avg_vol) # Double average volume
        
        # 3. Support Proximity (Optional: Price is near 20 SMA or a swing low)
        # Simplified: Just strong action
        
        if is_green and high_vol:
             return {
                "signal": "BUY",
                "confidence": 0.65,
                "stop_loss": current['Low'] * 0.98,
                "target": current['Close'] * 1.08,
                "reason": f"High Volume ({current['Volume_Ratio']:.1f}x) Bullish Candle"
            }
            
        return None
