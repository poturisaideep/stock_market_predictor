"""
Multi-Timeframe Analysis Module
Provides trend and momentum confirmation across Weekly, Daily, and 4-Hour charts.
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, Tuple, Optional
import config
from logger_config import trading_logger, log_error

class MTFAnalyzer:
    _cache: Dict[str, Dict] = {} # {symbol: {tf: df, timestamp: datetime}}

    @classmethod
    def get_composite_score(cls, symbol: str, daily_df: pd.DataFrame) -> Tuple[float, Dict[str, float]]:
        """
        Calculate a 100-point score across 3 timeframes.
        """
        scores = {
            "weekly": cls._calculate_weekly_score(symbol),
            "h4": cls._calculate_4h_score(symbol),
            "daily": cls._calculate_daily_score(daily_df)
        }
        
        total_score = sum(scores.values())
        return total_score, scores

    @classmethod
    def _calculate_weekly_score(cls, symbol: str) -> float:
        """Weekly Trend Filter (40 pts)"""
        try:
            df = cls._fetch_data(symbol, interval="1wk", period="2y")
            if df is None or len(df) < config.WEEKLY_SMA_PERIOD:
                return 0.0
            
            close = float(df['Close'].iloc[-1])
            sma_weekly = float(df['Close'].rolling(window=config.WEEKLY_SMA_PERIOD).mean().iloc[-1])
            
            # Required for long: Price > Weekly SMA
            if close <= sma_weekly:
                return 0.0
                
            # Strength score: 0 to 40 pts
            distance_pct = (close - sma_weekly) / sma_weekly
            # Max score at 5% distance
            score = min(40.0, (distance_pct / 0.05) * 40.0)
            return round(score, 2)
        except Exception as e:
            log_error("MTF", f"Weekly score failed for {symbol}", e)
            return 0.0

    @classmethod
    def _calculate_4h_score(cls, symbol: str) -> float:
        """4-Hour Momentum Confirmation (30 pts)"""
        try:
            # 4h data for last 30 days
            df = cls._fetch_data(symbol, interval="1h", period="1mo") # yfinance 4h is buggy, use 1h and resample
            if df is None or len(df) < 50:
                return 0.0
                
            # Resample to 4h
            df4h = df.resample('4h').agg({
                'Open': 'first',
                'High': 'max',
                'Low': 'min',
                'Close': 'last',
                'Volume': 'sum'
            }).dropna()

            if len(df4h) < 15:
                return 0.0

            # 4H RSI
            delta = df4h['Close'].diff()
            gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
            loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
            rs = gain / loss
            rsi = 100 - (100 / (1+rs))
            
            current_rsi = rsi.iloc[-1]
            prev_rsi = rsi.iloc[-2]
            
            # Confirmation: RSI crossed above threshold in last 2 bars
            rsi_recovery = (current_rsi >= config.H4_RSI_RECOVERY_THRESHOLD > prev_rsi) or \
                          (prev_rsi >= config.H4_RSI_RECOVERY_THRESHOLD > rsi.iloc[-3])

            # 4H Volume Surge
            avg_vol = df4h['Volume'].rolling(window=20).mean().iloc[-1]
            current_vol = df4h['Volume'].iloc[-1]
            vol_confirmed = current_vol > (avg_vol * config.MT_H4_VOL_MULT)
            
            score = 0.0
            if rsi_recovery: score += 15.0
            if vol_confirmed: score += 15.0
            
            return score
        except Exception as e:
            log_error("MTF", f"4H score failed for {symbol}", e)
            return 0.0

    @classmethod
    def _calculate_daily_score(cls, df: pd.DataFrame) -> float:
        """Daily Setup Quality (30 pts)"""
        try:
            if len(df) < 20: return 0.0
            
            close = df['Close'].iloc[-1]
            rsi = cls._calculate_rsi(df)
            avg_vol = df['Volume'].rolling(window=20).mean().iloc[-1]
            current_vol = df['Volume'].iloc[-1]
            
            score = 0.0
            # RSI Condition (Oversold but not crashing)
            if 30 <= rsi <= 45: score += 10.0
            
            # Volume Expansion
            if current_vol > (avg_vol * 1.1): score += 10.0
            
            # Price > SMA200
            sma200 = df['Close'].rolling(window=200).mean().iloc[-1] if len(df) >= 200 else 0
            if close > sma200: score += 10.0
            
            return score
        except:
            return 0.0

    @classmethod
    def _fetch_data(cls, symbol: str, interval: str, period: str) -> Optional[pd.DataFrame]:
        cache_key = f"{symbol}_{interval}"
        now = datetime.now()
        
        # Cache for 4 hours (Weekly/H4 don't change fast)
        if cache_key in cls._cache:
            entry = cls._cache[cache_key]
            if (now - entry['timestamp']).total_seconds() < 14400: # 4h
                return entry['df']
        
        try:
            df = yf.download(symbol, period=period, interval=interval, progress=False)
            if not df.empty:
                # Robustly handle MultiIndex columns from newer yfinance
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                
                cls._cache[cache_key] = {'df': df, 'timestamp': now}
                return df
        except:
            pass
        return None

    @staticmethod
    def _calculate_rsi(df: pd.DataFrame, period=14):
        delta = df['Close'].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        rs = gain / loss
        return 100 - (100 / (1+rs)).iloc[-1]
