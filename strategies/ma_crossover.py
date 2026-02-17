from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional

class MACrossoverStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("MACrossover")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 50:
            return None
            
        # Calculate SMA 10 and SMA 50
        df['SMA_10'] = df['Close'].rolling(10).mean()
        df['SMA_50'] = df['Close'].rolling(50).mean()
        
        current = df.iloc[-1]
        prev = df.iloc[-2]
        
        # 1. Crossover Check
        # Current 10 > 50 AND Prev 10 <= 50
        crossover = (current['SMA_10'] > current['SMA_50']) and \
                    (prev['SMA_10'] <= prev['SMA_50'])
                    
        if crossover:
             return {
                "signal": "BUY",
                "confidence": 0.75,
                "stop_loss": current['SMA_50'],
                "target": current['Close'] * 1.20, # Trend plays have larger targets
                "reason": "SMA 10/50 Golden Cross"
            }
            
        return None
