"""
Enhanced Stops Module - Sophisticated multi-level exit system
Calculates volatility, support, time-decay, and momentum reversal stops.
"""

import pandas as pd
import numpy as np
import stop_loss_config as sl_cfg
import config
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Optional
from logger_config import trading_logger

class ExitEngine:
    @staticmethod
    def calculate_volatility_stop(peak_price: float, atr: float) -> float:
        """ATR-based trailing stop from peak price"""
        return peak_price - (atr * config.TRAILING_SL_ATR_MULT)

    @staticmethod
    def calculate_support_stop(df: pd.DataFrame) -> float:
        """Support-based stop: 1% below nearest swing low in last 20 days"""
        lookback = sl_cfg.SUPPORT_LOOKBACK_DAYS
        if len(df) < lookback:
            return 0.0
            
        recent_data = df.tail(lookback)
        support_level = recent_data['Low'].min()
        return support_level * 0.99

    @staticmethod
    def calculate_time_decay_stop(entry_price: float, current_price: float, entry_date_str: str) -> float:
        """Time-decay stop: Tighten stop by 2% per day after 10 days"""
        try:
            entry_date = datetime.strptime(entry_date_str, "%Y-%m-%d")
            days_held = (datetime.now() - entry_date).days
            
            if days_held < sl_cfg.TIME_DECAY_START_DAY:
                return 0.0
                
            decay_days = days_held - sl_cfg.TIME_DECAY_START_DAY
            # Tighten the floor by 2% per day held beyond the threshold
            tightening_factor = decay_days * sl_cfg.TIME_DECAY_RATE
            floor_price = entry_price * (1 + tightening_factor)
            
            # Don't set stop above current price unless we are in heavy profit
            return min(floor_price, current_price * 0.98)
        except:
            return 0.0

    @staticmethod
    def check_momentum_reversal(df: pd.DataFrame) -> Tuple[bool, str]:
        """
        Check for momentum exhaustion:
        1. RSI < 30 from above
        2. Closed below 5-day EMA for 3 consecutive days
        """
        if len(df) < 20:
            return False, ""

        # 1. RSI exhaustion
        if 'RSI' in df.columns:
            latest_rsi = df.iloc[-1]['RSI']
            prev_rsi = df.iloc[-2]['RSI']
            if latest_rsi < sl_cfg.RSI_OVERSOLD_THRESHOLD and prev_rsi >= sl_cfg.RSI_OVERSOLD_THRESHOLD:
                return True, "RSI exhaustion (<30)"

        # 2. 5-day EMA reversal
        ema_5 = df['Close'].ewm(span=sl_cfg.EMA_FAST_PERIOD, adjust=False).mean()
        closes = df['Close'].tail(3)
        emas = ema_5.tail(3)
        
        if all(closes < emas):
            return True, "Below 5-day EMA (3 days)"

        return False, ""

    @staticmethod
    def calculate_partial_profit_lock(entry_price: float, current_price: float) -> float:
        """Lock in 5% profit if price hit +7%"""
        profit_pct = (current_price - entry_price) / entry_price
        if profit_pct >= sl_cfg.PARTIAL_PROFIT_TRIGGER:
            return entry_price * (1 + sl_cfg.PARTIAL_PROFIT_LOCK)
        return 0.0

    @classmethod
    def calculate_optimal_stop(cls, position: Dict, df: pd.DataFrame) -> Tuple[float, str]:
        """
        Calculates all 4 stop types and returns the tightest (most conservative) stop.
        """
        entry_price = position.get('entry_price', 0.0)
        current_price = df.iloc[-1]['Close']
        peak_price = max(position.get('peak_price', 0.0), current_price)
        atr = df.iloc[-1].get('ATR', 0.0)
        entry_date = position.get('entry_date', datetime.now().strftime("%Y-%m-%d"))

        stops = []
        
        # 1. Volatility Stop
        vol_stop = cls.calculate_volatility_stop(peak_price, atr)
        if vol_stop > 0:
            stops.append((vol_stop, "Volatility (ATR)"))
            
        # 2. Support Stop
        supp_stop = cls.calculate_support_stop(df)
        if supp_stop > 0:
            stops.append((supp_stop, "Support (Swing Low)"))
            
        # 3. Time Decay Stop
        time_stop = cls.calculate_time_decay_stop(entry_price, current_price, entry_date)
        if time_stop > 0:
            stops.append((time_stop, "Time-Decay"))
            
        # 4. Profit Locking
        profit_lock = cls.calculate_partial_profit_lock(entry_price, current_price)
        if profit_lock > 0:
            stops.append((profit_lock, "Partial Profit Lock"))

        if not stops:
            # Fallback to initial stop loss in position meta
            return position.get('stop_loss', current_price * 0.95), "Initial/Fallback"

        # Get highest price (tightest stop)
        optimal_stop, active_type = max(stops, key=lambda x: x[0])
        
        # Check Momentum Reversal (Separate from price level stop)
        rev_triggered, rev_reason = cls.check_momentum_reversal(df)
        if rev_triggered:
            # If momentum reversal triggered, effectively move stop to current price
            # to force exit in the next check cycle
            return current_price + 0.01, f"Momentum Reversal ({rev_reason})"

        return optimal_stop, active_type
