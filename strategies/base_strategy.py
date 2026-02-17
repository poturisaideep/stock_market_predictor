from typing import Dict, Optional
import pandas as pd
from abc import ABC, abstractmethod

class BaseStrategy(ABC):
    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def analyze(self, df: pd.DataFrame) -> Optional[Dict]:
        """
        Analyze the dataframe and return a signal if conditions are met.
        
        Args:
            df: DataFrame containing OHLCV data with indicators
            
        Returns:
            Dict with keys:
                - signal: "BUY", "SELL" (optional)
                - confidence: float (0.0 to 1.0)
                - stop_loss: float
                - target: float
                - reason: str
            OR None if no signal
        """
        pass
