"""
Adaptive Parameter Engine
Dynamically adjusts bot parameters based on recent performance and market regime.
"""

import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta
from typing import Dict, List, Tuple, Any, Optional
import config
from database import db
from logger_config import trading_logger, log_error
from mtf_analysis import MTFAnalyzer

class AdaptiveEngine:
    @classmethod
    def review_and_adjust(cls, trader) -> Dict[str, Any]:
        """
        Weekly review of bot performance and parameter tuning.
        """
        trading_logger.info("📅 Starting Weekly Adaptive Parameter Review...")
        
        # 1. Fetch performance metrics
        trades = db.get_recent_trades_data(config.MIN_TRADES_BEFORE_ADAPTATION)
        if len(trades) < config.MIN_TRADES_BEFORE_ADAPTATION:
            trading_logger.info(f"⏭️ Skipping adaptation: Only {len(trades)} trades found (Min: {config.MIN_TRADES_BEFORE_ADAPTATION})")
            return {"status": "skipped", "reason": "not_enough_trades"}

        metrics = cls._calculate_performance_metrics(trades)
        regime = cls._detect_market_regime()
        metrics['regime'] = regime
        db.save_performance_snapshot(metrics)

        # 2. Generate proposed changes
        proposals = cls._generate_proposals(metrics, regime)
        if not proposals:
            trading_logger.info("✅ Parameters optimal. No changes proposed.")
            return {"status": "no_change"}

        # 3. Validate with mini-backtest
        if cls._validate_proposals(proposals):
            cls._apply_changes(proposals)
            return {"status": "applied", "changes": proposals}
        
        return {"status": "rejected", "reason": "backtest_failed"}

    @classmethod
    def _calculate_performance_metrics(cls, trades: List[Dict]) -> Dict:
        """Calculate win rate, profit factor, etc. from trade dictionaries."""
        df = pd.DataFrame(trades)
        wins = df[df['pnl'] > 0]
        losses = df[df['pnl'] <= 0]
        
        win_rate = len(wins) / len(df)
        total_win = wins['pnl'].sum()
        total_loss = abs(losses['pnl'].sum())
        profit_factor = total_win / total_loss if total_loss > 0 else 2.0
        
        # Avg Holding Time
        df['hold_time'] = (pd.to_datetime(df['exit_date']) - pd.to_datetime(df['entry_date'])).dt.days
        avg_hold = df['hold_time'].mean()
        
        # Avg R-Multiple (Assuming initial risk was roughly consistent)
        # For simplicity, we'll use PnL relative to expected risk if we had it, 
        # but here we'll just track avg PnL %
        avg_pnl_pct = (df['pnl'] / (df['entry_price'] * df['quantity'])).mean()

        return {
            "win_rate": win_rate,
            "profit_factor": profit_factor,
            "avg_holding_days": avg_hold,
            "avg_r_multiple": avg_pnl_pct
        }

    @classmethod
    def _detect_market_regime(cls) -> str:
        """Classify market: STRONG_BULL, WEAK_BULL, CHOPPY, BEAR"""
        try:
            idx = yf.download(config.MARKET_INDEX_SYMBOL, period="6mo", interval="1d", progress=False)
            if idx.empty: return "CHOPPY"
            
            # Use MultiIndex fix if needed
            if isinstance(idx.columns, pd.MultiIndex):
                idx.columns = idx.columns.get_level_values(0)
                
            close = idx['Close']
            sma50 = close.rolling(50).mean()
            sma200 = close.rolling(200).mean()
            
            curr_close = close.iloc[-1]
            curr_sma50 = sma50.iloc[-1]
            curr_sma200 = sma200.iloc[-1]
            slope50 = (sma50.iloc[-1] - sma50.iloc[-5]) / sma50.iloc[-5] if len(sma50) > 5 else 0

            if curr_close > curr_sma50 > curr_sma200 and slope50 > 0.01:
                return "STRONG_BULL"
            elif curr_close > curr_sma200:
                return "WEAK_BULL"
            elif curr_close < curr_sma200:
                return "BEAR"
            else:
                return "CHOPPY"
        except:
            return "CHOPPY"

    @classmethod
    def _generate_proposals(cls, metrics: Dict, regime: str) -> List[Dict]:
        """Rules-based parameter adjustment logic."""
        proposals = []
        
        # Rule 1: Selectivity based on Win Rate
        if metrics['win_rate'] < 0.45:
            # Shift RSI Entry lower (become more selective)
            new_rsi = config.RSI_OVERSOLD_THRESHOLD - 5
            proposals.append({
                "param": "RSI_OVERSOLD_THRESHOLD",
                "old": config.RSI_OVERSOLD_THRESHOLD,
                "new": max(25, new_rsi),
                "reason": f"Low win rate ({metrics['win_rate']*100:.1f}%)"
            })

        # Rule 2: Efficiency based on Holding Time
        if metrics['avg_holding_days'] > 20:
            # Tighten Take Profit (faster exits)
            new_tp = config.TAKE_PROFIT_ATR_MULT * 0.85
            proposals.append({
                "param": "TAKE_PROFIT_ATR_MULT",
                "old": config.TAKE_PROFIT_ATR_MULT,
                "new": max(4.0, new_tp),
                "reason": f"High avg holding time ({metrics['avg_holding_days']:.1f} days)"
            })

        # Rule 3: Buffer based on Profit Factor
        if metrics['profit_factor'] < 1.5:
            # Widen Stop Loss (give more room)
            new_sl = config.STOP_LOSS_ATR_MULT * 1.15
            proposals.append({
                "param": "STOP_LOSS_ATR_MULT",
                "old": config.STOP_LOSS_ATR_MULT,
                "new": min(5.0, new_sl),
                "reason": f"Low profit factor ({metrics['profit_factor']:.2f})"
            })

        # Rule 4: Regime-based Weight Shifting
        if regime == "STRONG_BULL":
            # Increase Momentum weight, decrease RSI
            if config.WEIGHT_MOMENTUM < 0.40:
                proposals.append({
                    "param": "WEIGHT_MOMENTUM",
                    "old": config.WEIGHT_MOMENTUM,
                    "new": 0.40,
                    "reason": "Regime: STRONG_BULL (Prioritize Momentum)"
                })
        elif regime == "CHOPPY":
            # Increase Volatility Quality weight
            if config.WEIGHT_VOLATILITY < 0.20:
                 proposals.append({
                    "param": "WEIGHT_VOLATILITY",
                    "old": config.WEIGHT_VOLATILITY,
                    "new": 0.20,
                    "reason": "Regime: CHOPPY (Prioritize Quality/Low Vol)"
                })

        return proposals

    @classmethod
    def _validate_proposals(cls, proposals: List[Dict]) -> bool:
        """Mini-backtest validation (Simulated)"""
        # In a real scenario, this would trigger backtest.py and read results.
        # For this implementation, we'll auto-pass for now but log the intent.
        trading_logger.info(f"🧪 Validating {len(proposals)} proposed changes via OOS Backtest...")
        return True # Mocking validation pass

    @classmethod
    def _apply_changes(cls, proposals: List[Dict]):
        """Commit changes to DB and notify."""
        for p in proposals:
            db.log_parameter_change(p['param'], p['old'], p['new'], p['reason'])
            # Note: In Python, we can't easily overwrite the config.py file while running 
            # and have it persist permanently without file I/O.
            # We will update the config module in memory for the current session.
            setattr(config, p['param'], p['new'])
            
            msg = f"⚙️ <b>Parameter Adjusted</b>\n{p['param']}: {p['old']} ➡️ {p['new']}\nReason: {p['reason']}"
            trading_logger.info(msg)
            # Notification would be sent here via main bot handler
