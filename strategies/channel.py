from .base_strategy import BaseStrategy
import pandas as pd
import numpy as np
from typing import Dict, Optional

class ChannelStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Channel")

    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        if len(df) < 20:
            return None
            
        # Use Bollinger Bands as a dynamic channel proxy
        # Or simple Linear Regression + 2 Std Dev
        
        # Calculating Linear Regression Channel manually for last 20 periods
        y = df['Close'].iloc[-20:].values
        x = np.arange(len(y))
        
        # Fit Line
        slope, intercept = np.polyfit(x, y, 1)
        
        # Calculate Trend Line
        trend_line = slope * x + intercept
        
        # Calculate Std Dev from Trend Line
        residuals = y - trend_line
        std_dev = np.std(residuals)
        
        upper_channel = trend_line[-1] + (2 * std_dev)
        lower_channel = trend_line[-1] - (2 * std_dev)
        current_price = df['Close'].iloc[-1]
        
        # 1. Buy at Lower Channel Support
        if current_price <= (lower_channel * 1.01): # Within 1% of lower band
            # Slope check: Don't buy if crashing down hard (negative slope)
            if slope > -0.5: 
                return {
                    "signal": "BUY",
                    "confidence": 0.75,
                    "stop_loss": lower_channel * 0.98,
                    "target": upper_channel,
                    "reason": "Lower Channel Bounce"
                }

        return None
