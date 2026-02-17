from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class MomentumStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Momentum")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 50:
            return None
        
        # Calculate MACD Manually (No pandas_ta dependency)
        if 'MACD_12_26_9' not in df.columns:
            exp12 = df['Close'].ewm(span=12, adjust=False).mean()
            exp26 = df['Close'].ewm(span=26, adjust=False).mean()
            df['MACD_12_26_9'] = exp12 - exp26
            df['MACDs_12_26_9'] = df['MACD_12_26_9'].ewm(span=9, adjust=False).mean()

        # Calculate Stochastic Manually
        if 'STOCHk_14_3_3' not in df.columns:
            low_min = df['Low'].rolling(14).min()
            high_max = df['High'].rolling(14).max()
            
            # Fast Stochastic %K
            df['STOCH_K'] = 100 * ((df['Close'] - low_min) / (high_max - low_min))
            # Slow Stochastic %D (3-period SMA of %K)
            df['STOCHk_14_3_3'] = df['STOCH_K'].rolling(3).mean() 

        current = df.iloc[-1]
        prev = df.iloc[-2]
        
        # 1. MACD Cross Up
        # Current MACD > Signal AND Prev MACD < Signal
        macd_cross = (current['MACD_12_26_9'] > current['MACDs_12_26_9']) and \
                     (prev['MACD_12_26_9'] <= prev['MACDs_12_26_9'])
                     
        # 2. Stochastic Confluence (Overbought/Oversold logic)
        # Momentum Buy: Stoch %K is rising but not yet extreme > 80
        # Or simple confirmation: Stoch > 20 (Exiting oversold)
        stoch_k = current.get('STOCHk_14_3_3', 50)
        stoch_ok = 20 < stoch_k < 80

        if macd_cross and stoch_ok:
             return {
                "signal": "BUY",
                "confidence": 0.75,
                "stop_loss": current['Close'] * 0.95, 
                "target": current['Close'] * 1.10,
                "reason": "MACD Bullish Crossover"
            }
            
        return None
