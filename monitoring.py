"""
Monitoring Module - Real-time alerts and health tracking
Integrates with Telegram for instant notifications.
"""

import requests
import os
import time
from datetime import datetime
from typing import Dict, List, Optional, Any
import config
from logger_config import log_error, trading_logger
from database import db

class TelegramClient:
    def __init__(self):
        self.token = config.TELEGRAM_BOT_TOKEN
        self.chat_id = config.TELEGRAM_CHAT_ID
        self.enabled = bool(self.token and self.chat_id)

    def send_message(self, text: str, priority: str = 'normal'):
        """Send message to Telegram with priority highlights"""
        if not self.enabled:
            return

        emoji = "ℹ️"
        if priority == 'high':
            emoji = "⚠️"
        elif priority == 'critical':
            emoji = "🚨"

        formatted_text = f"{emoji} <b>Trading Bot Alert</b>\n\n{text}"
        
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": formatted_text,
            "parse_mode": "HTML"
        }

        try:
            response = requests.post(url, json=payload, timeout=10)
            if not response.ok:
                trading_logger.error(f"Failed to send Telegram alert: {response.text}")
        except Exception as e:
            trading_logger.error(f"Telegram API connection error: {e}")

class MonitoringManager:
    def __init__(self, trader):
        self.trader = trader
        self.telegram = TelegramClient()
        self.last_heartbeat = 0
        self.last_reconciliation = 0

    def send_trade_alert(self, symbol: str, quantity: int, price: float, side: str, strategy: str = "Quality Pullback"):
        """Notify on trade execution"""
        msg = (
            f"<b>🚀 Trade Executed: {side}</b>\n"
            f"Symbol: {symbol}\n"
            f"Quantity: {quantity}\n"
            f"Price: ₹{price:,.2f}\n"
            f"Value: ₹{quantity * price:,.2f}\n"
            f"Strategy: {strategy}"
        )
        self.telegram.send_message(msg, priority='high' if side == 'BUY' else 'normal')

    def send_summary(self, stats: Dict[str, Any]):
        """Send daily performance summary"""
        msg = (
            f"<b>📊 Daily Performance Summary</b>\n"
            f"Date: {datetime.now().strftime('%Y-%m-%d')}\n"
            f"Total P&L: {stats.get('pnl_pct', 0):.2f}%\n"
            f"Open Positions: {stats.get('pos_count', 0)}\n"
            f"Current Balance: ₹{stats.get('balance', 0):,.2f}\n"
            f"Status: {stats.get('status', 'Active')}"
        )
        self.telegram.send_message(msg)

    def check_health(self) -> Dict[str, Any]:
        """Verify API and Database connectivity"""
        health = {
            "api": False,
            "db": False,
            "timestamp": datetime.now()
        }

        # Check API
        try:
            profile = self.trader.get_profile()
            health["api"] = profile is not None
        except:
            health["api"] = False

        # Check DB
        try:
            health["db"] = len(db.get_active_positions()) >= 0
        except:
            health["db"] = False

        # Alert if unhealthy
        if not health["api"]:
            self.telegram.send_message("❌ <b>CRITICAL: Angel One API Disconnected!</b>", priority='critical')
        if not health["db"]:
            self.telegram.send_message("❌ <b>CRITICAL: SQLite Database Error!</b>", priority='critical')

        return health

    def heartbeat(self):
        """Periodic status update during market hours"""
        now = time.time()
        if now - self.last_heartbeat > (config.HEARTBEAT_INTERVAL_MINS * 60):
            self.last_heartbeat = now
            msg = f"💓 <b>Bot Heartbeat</b>\nTime: {datetime.now().strftime('%H:%M:%S')}\nStatus: System Nominal"
            self.telegram.send_message(msg)

    def reconcile_positions(self, broker_positions: List[Dict]):
        """Detect mismatch between Broker and Local DB"""
        now = time.time()
        if now - self.last_reconciliation < (config.RECONCILIATION_INTERVAL_MINS * 60):
            return

        self.last_reconciliation = now
        db_positions = db.get_active_positions()
        
        broker_symbols = {p['symbol'] for p in broker_positions}
        db_symbols = {p['symbol'] for p in db_positions}

        mismatch = []
        # Missing in DB
        for s in broker_symbols:
            if s not in db_symbols:
                mismatch.append(f"Missing in DB: {s}")
        
        # Missing in Broker
        for s in db_symbols:
            if s not in broker_symbols:
                mismatch.append(f"Ghost in DB: {s}")

        if mismatch:
            alert_msg = "🚨 <b>Position Reconciliation Error!</b>\n" + "\n".join(mismatch)
            self.telegram.send_message(alert_msg, priority='critical')
            trading_logger.error(f"RECONCILIATION_ERROR | {mismatch}")
        else:
            trading_logger.info("✅ Position reconciliation successful.")

class PerformanceMetrics:
    @staticmethod
    def calculate_live_metrics() -> Dict[str, Any]:
        """Fetch trades from DB and calculate risk metrics"""
        try:
            with db._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT pnl FROM trades WHERE pnl IS NOT NULL")
                pnls = [row['pnl'] for row in cursor.fetchall()]
            
            if len(pnls) < 2:
                return {"sharpe": 0.0, "win_rate": 0.0, "drawdown": 0.0}

            import numpy as np
            pnls_array = np.array(pnls)
            
            # Simple Sharpe (PnL based, not return based, but useful for relative tracking)
            avg_pnl = np.mean(pnls_array)
            std_pnl = np.std(pnls_array)
            sharpe = (avg_pnl / std_pnl) * np.sqrt(252) if std_pnl > 0 else 0
            
            win_rate = len(pnls_array[pnls_array > 0]) / len(pnls_array)
            
            # Max Drawdown (Cumulative PnL)
            cum_pnl = np.cumsum(pnls_array)
            peak = np.maximum.accumulate(cum_pnl)
            drawdown = np.max(peak - cum_pnl)
            
            return {
                "sharpe": float(sharpe),
                "win_rate": float(win_rate),
                "drawdown": float(drawdown)
            }
        except Exception as e:
            log_error("METRICS", "Failed to calculate live metrics", e)
            return {"sharpe": 0.0, "win_rate": 0.0, "drawdown": 0.0}
