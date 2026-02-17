from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class GapStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Gap")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 2:
            return None
            
        current = df.iloc[-1]
        prev = df.iloc[-2]
        
        # 1. Identify Gap Up
        # Today's Open > Prev High
        is_gap_up = current['Open'] > (prev['High'] * 1.005) # At least 0.5% Gap
        
        if is_gap_up:
            # 2. Continuation Check
            # Current price is sustaining above the Open
            if current['Close'] > current['Open']:
                # Analyze Volume: Strength Required
                avg_vol = df['Volume'].iloc[-20:].mean()
                if current['Volume'] > avg_vol:
                     return {
                        "signal": "BUY",
                        "confidence": 0.8,
                        "stop_loss": prev['High'], # Gap fill is the stop
                        "target": current['Open'] * 1.05, # Intraday/Short swing target
                        "reason": f"High Volume Gap Up Continuation"
                    }
        
        return None
