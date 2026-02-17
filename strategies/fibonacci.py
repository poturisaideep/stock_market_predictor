from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class FibonacciStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Fibonacci")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 50:
            return None
            
        # 1. Identify Recent High and Low (Swing High/Low of last 50 days)
        # We assume an uptrend context: Price made a high and is correcting
        recent_high = df['High'].iloc[-50:].max()
        recent_low = df['Low'].iloc[-50:].min()
        
        diff = recent_high - recent_low
        if diff == 0: return None
        
        # Calculate Fib Levels
        fib_618 = recent_high - (diff * 0.618)
        fib_500 = recent_high - (diff * 0.500)
        
        current_price = df['Close'].iloc[-1]
        
        # 2. Check if price is near 61.8% Retracement (Golden Ratio)
        # We allow a small buffer (e.g., +/- 1%)
        if (fib_618 * 0.99) <= current_price <= (fib_618 * 1.01):
            
            return {
                "signal": "BUY",
                "confidence": 0.7,
                "stop_loss": recent_low, # Stop below the swing low
                "target": recent_high, # Target back to highs
                "reason": f"Fibonacci 61.8% Retracement"
            }
            
        # 3. Check 50% Retracement
        elif (fib_500 * 0.99) <= current_price <= (fib_500 * 1.01):
             return {
                "signal": "BUY",
                "confidence": 0.65,
                "stop_loss": fib_618,
                "target": recent_high,
                "reason": f"Fibonacci 50% Retracement"
            }
            
        return None
