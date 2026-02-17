from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class ReversalStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Reversal")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 2:
            return None
            
        current = df.iloc[-1]
        prev = df.iloc[-2]
        
        # 1. Extreme Oversold Condition
        if current['RSI'] < 30:
            
            # 2. Reversal Candle Confirmation (Hammer / Bullish Engulfing Logic)
            # Simple Hammer: Lower shadow is 2x body, close near high
            body = abs(current['Close'] - current['Open'])
            lower_shadow = min(current['Open'], current['Close']) - current['Low']
            upper_shadow = current['High'] - max(current['Open'], current['Close'])
            
            is_hammer = (lower_shadow > 2 * body) and (upper_shadow < body)
            
            # Bullish Engulfing: Current Green engulfs Prev Red
            is_engulfing = (current['Close'] > prev['Open']) and \
                           (current['Open'] < prev['Close']) and \
                           (current['Close'] > current['Open']) and \
                           (prev['Close'] < prev['Open'])

            if is_hammer or is_engulfing:
                 return {
                    "signal": "BUY",
                    "confidence": 0.7, # Reversals are risky
                    "stop_loss": current['Low'] * 0.99, # Below the wick
                    "target": current['Close'] * 1.05, # Quick scalps usually
                    "reason": f"RSI Oversold ({current['RSI']:.1f}) + Pattern"
                }
                
        return None
