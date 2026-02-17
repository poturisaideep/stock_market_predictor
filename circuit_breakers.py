"""
Circuit Breakers Module - Portfolio Protection Layer
Implements safety triggers to halt trading during extreme scenarios.
"""

import time
import requests
import config
from datetime import datetime, timedelta
from typing import Tuple, Optional, List, Dict
from database import db
from logger_config import trading_logger, log_error

class BreakerManager:
    def __init__(self, trader):
        self.trader = trader
        self.last_crash_check = 0

    def check_all_breakers(self, open_positions_count: int) -> Tuple[bool, str, float]:
        """
        Global safety check before any trading action.
        Returns: (is_allowed, reason_if_blocked, sizing_multiplier)
        """
        # 1. Frequency Breaker
        freq_allowed, freq_reason = self._check_frequency()
        if not freq_allowed:
            return False, freq_reason, 0.0

        # 2. Consecutive Loss Breaker
        loss_allowed, loss_reason = self._check_consecutive_losses()
        if not loss_allowed:
            return False, loss_reason, 0.0

        # 3. Market Crash Breaker (Nifty 50)
        crash_state, crash_reason = self._check_market_crash()
        if crash_state == "EMERGENCY":
            return False, f"EMERGENCY | {crash_reason}", 0.0
        elif crash_state == "PAUSED":
            return False, f"PAUSE | {crash_reason}", 0.0

        # 4. Drawdown Scaling
        drawdown_pct = self._calculate_drawdown()
        multiplier = 1.0
        
        if drawdown_pct >= config.DRAWDOWN_HALT_LEVEL:
            return False, f"CRITICAL DRAWDOWN ({drawdown_pct*100:.1f}%)", 0.0
        elif drawdown_pct >= config.DRAWDOWN_WARNING_LEVEL:
            multiplier = 0.5
            trading_logger.warning(f"⚠️ DRAWDOWN WARNING: Scaling position sizes by 50% ({drawdown_pct*100:.1f}%)")

        return True, "SYSTEM_NOMINAL", multiplier

    def _check_frequency(self) -> Tuple[bool, str]:
        """Max trades per day/week"""
        daily_count = db.get_trade_count_since(1)
        if daily_count >= config.MAX_DAILY_TRADES:
            return False, f"Daily trade limit hit ({daily_count})"
            
        weekly_count = db.get_trade_count_since(7)
        if weekly_count >= config.MAX_WEEKLY_TRADES:
            return False, f"Weekly trade limit hit ({weekly_count})"
            
        return True, ""

    def _check_consecutive_losses(self) -> Tuple[bool, str]:
        """Pause after 3 consecutive losses"""
        # Check if already in cooldown
        cooldown_until_str = db.get_system_state("cooldown_until")
        if cooldown_until_str:
            cooldown_until = datetime.strptime(cooldown_until_str, "%Y-%m-%d %H:%M:%S")
            if datetime.now() < cooldown_until:
                return False, f"Consecutive loss cooldown until {cooldown_until_str}"

        outcomes = db.get_recent_trade_outcomes(config.CONSECUTIVE_LOSS_LIMIT)
        if len(outcomes) >= config.CONSECUTIVE_LOSS_LIMIT and all(x < 0 for x in outcomes):
            # Trigger Cooldown (24 hours)
            cooldown_time = datetime.now() + timedelta(hours=24)
            db.set_system_state("cooldown_until", cooldown_time.strftime("%Y-%m-%d %H:%M:%S"))
            msg = f"🛑 BREAKER TRIGGERED: {config.CONSECUTIVE_LOSS_LIMIT} Consecutive Losses. Entering 24h cooldown."
            trading_logger.critical(msg)
            return False, msg

        return True, ""

    def _check_market_crash(self) -> Tuple[str, str]:
        """Nifty 50 intraday delta check"""
        now = time.time()
        if now - self.last_crash_check < 300: # Every 5 minutes
            return db.get_system_state("market_state", "NORMAL"), ""

        self.last_crash_check = now
        try:
            # We use yfinance to check Nifty 50 (^NSEI)
            import yfinance as yf
            ticker = yf.Ticker(config.MARKET_INDEX_SYMBOL)
            hist = ticker.history(period="2d")
            if len(hist) < 2:
                return "NORMAL", ""
                
            open_price = hist.iloc[-1]['Open']
            current_price = hist.iloc[-1]['Close']
            delta = (current_price - open_price) / open_price

            if delta <= -config.MARKET_EMERGENCY_THRESHOLD:
                db.set_system_state("market_state", "EMERGENCY")
                return "EMERGENCY", f"Market crash detected: {delta*100:.1f}%"
            elif delta <= -config.MARKET_CRASH_THRESHOLD:
                db.set_system_state("market_state", "PAUSED")
                return "PAUSED", f"Market weakness detected: {delta*100:.1f}%"
            else:
                db.set_system_state("market_state", "NORMAL")
                return "NORMAL", ""
        except:
            return "NORMAL", ""

    def _calculate_drawdown(self) -> float:
        """Calculate max drawdown from last 30 daily performance records"""
        try:
            with db._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT ending_capital FROM daily_performance ORDER BY date DESC LIMIT 30")
                values = [row['ending_capital'] for row in cursor.fetchall()]
                
            if len(values) < 2:
                return 0.0
                
            peaks = [max(values[:i+1]) for i in range(len(values))]
            drawdowns = [(peaks[i] - values[i]) / peaks[i] for i in range(len(values))]
            return max(drawdowns)
        except:
            return 0.0
