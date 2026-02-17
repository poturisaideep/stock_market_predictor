from .base_strategy import BaseStrategy
import pandas as pd
from typing import Dict, Optional
from datetime import date, timedelta
from corporate_events import event_manager # Use existing event manager

class EarningsStrategy(BaseStrategy):
    def __init__(self):
        super().__init__("Earnings")

    def analyze(self, df: pd.DataFrame, symbol: str = None) -> Optional[Dict]:
        if not symbol:
            return None
            
        # 1. Check Upcoming Earnings
        event_date = event_manager.fetch_event_date(symbol)
        
        if event_date:
            days_to_event = (event_date - date.today()).days
            
            # Strategy A: Pre-Earnings Run-up (Enter 7-14 days before)
            if 7 <= days_to_event <= 14:
                # Check for uptrend context
                current = df.iloc[-1]
                if current['Close'] > current['SMA_50']:
                     return {
                        "signal": "BUY",
                        "confidence": 0.6,
                        "stop_loss": current['SMA_50'],
                        "target": current['Close'] * 1.10, # Sell before earnings
                        "reason": f"Pre-Earnings Run-up (Event in {days_to_event} days)"
                    }
                    
            # Strategy B: Post-Earnings Surprise
            # If event was yesterday and price is up > 5%
            elif days_to_event < 0 and days_to_event > -3:
                # Logic to detect surprise would need 'Earning Surprise %' data
                # For now we use price reaction
                current = df.iloc[-1]
                prev = df.iloc[-2]
                
                pct_change = (current['Close'] - prev['Close']) / prev['Close']
                if pct_change > 0.05: # 5% Gap up post earnings
                     return {
                        "signal": "BUY",
                        "confidence": 0.8,
                        "stop_loss": current['Open'],
                        "target": current['Close'] * 1.10,
                        "reason": "Post-Earnings Momentum"
                    }

        return None
