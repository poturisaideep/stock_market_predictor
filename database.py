"""
Database Module - SQLite tracking for trades and positions
Provides production-grade reliability, pooling, and migration.
"""

import sqlite3
import os
import json
import shutil
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import config
from logger_config import log_error, trading_logger

class DatabaseManager:
    def __init__(self, db_path: str = config.DB_PATH):
        self.db_path = db_path
        self.backup_dir = config.DB_BACKUP_DIR
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        os.makedirs(self.backup_dir, exist_ok=True)
        self._initialize_db()

    def _get_connection(self):
        """Returns a connection with dictionary factory for convenience."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _initialize_db(self):
        """Create tables if they don't exist."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                
                # Positions table (Active trades)
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS positions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL UNIQUE,
                    entry_price REAL NOT NULL,
                    entry_date TEXT NOT NULL,
                    quantity INTEGER NOT NULL,
                    peak_price REAL NOT NULL,
                    current_atr REAL,
                    stop_loss REAL,
                    sector TEXT,
                    beta REAL DEFAULT 1.0,
                    is_active INTEGER DEFAULT 1,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """)

                # Trades table (History)
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    exit_date TEXT,
                    exit_price REAL,
                    quantity INTEGER NOT NULL,
                    pnl REAL,
                    reason TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """)

                # Daily Performance table
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS daily_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT UNIQUE NOT NULL,
                    starting_capital REAL,
                    ending_capital REAL,
                    trades_count INTEGER,
                    win_rate REAL,
                    pnl_percent REAL
                )
                """)

                # System State table (Circuit Breakers)
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS system_state (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """)

                # Strategy Performance snapshots (for adaptation)
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS strategy_performance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT DEFAULT CURRENT_TIMESTAMP,
                    win_rate REAL,
                    profit_factor REAL,
                    avg_holding_days REAL,
                    avg_r_multiple REAL,
                    regime TEXT
                )
                """)

                # Parameter Adjustment History
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS parameter_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    parameter_name TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    reason TEXT,
                    timestamp TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """)

                # PAPER TRADING TABLES
                cursor.execute("""
                CREATE TABLE IF NOT EXISTS paper_positions (
                    symbol TEXT PRIMARY KEY,
                    entry_date TEXT,
                    entry_price REAL,
                    quantity INTEGER,
                    current_price REAL
                )
                """)

                cursor.execute("""
                CREATE TABLE IF NOT EXISTS paper_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT,
                    entry_date TEXT,
                    entry_price REAL,
                    exit_date TEXT,
                    exit_price REAL,
                    quantity INTEGER,
                    pnl REAL,
                    reason TEXT
                )
                """)

                cursor.execute("""
                CREATE TABLE IF NOT EXISTS paper_system_state (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """)
                
                conn.commit()
            trading_logger.info("✅ Database initialized successfully.")
        except Exception as e:
            log_error("DATABASE", "Initialization failed", e)
            raise

    def backup_database(self):
        """Create a timestamped backup of the database file."""
        try:
            if not os.path.exists(self.db_path):
                return
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = os.path.join(self.backup_dir, f"backup_{timestamp}.db")
            shutil.copy2(self.db_path, backup_path)
            
            # Keep only last 10 backups
            backups = sorted([os.path.join(self.backup_dir, f) for f in os.listdir(self.backup_dir)])
            if len(backups) > 10:
                for b in backups[:-10]:
                    os.remove(b)
        except Exception as e:
            log_error("DATABASE", "Backup failed", e)

    # --- Position Operations ---
    
    def upsert_position(self, pos_data: Dict[str, Any]):
        """Insert or update a position."""
        self.backup_database()
        query = """
        INSERT INTO positions (symbol, entry_price, entry_date, quantity, peak_price, current_atr, stop_loss, sector, beta, is_active, updated_at)
        VALUES (:symbol, :entry_price, :entry_date, :quantity, :peak_price, :current_atr, :stop_loss, :sector, :beta, 1, CURRENT_TIMESTAMP)
        ON CONFLICT(symbol) DO UPDATE SET
            quantity = excluded.quantity,
            peak_price = MAX(peak_price, excluded.peak_price),
            current_atr = excluded.current_atr,
            stop_loss = excluded.stop_loss,
            sector = COALESCE(excluded.sector, sector),
            beta = COALESCE(excluded.beta, beta),
            updated_at = CURRENT_TIMESTAMP
        """
        try:
            with self._get_connection() as conn:
                conn.execute(query, pos_data)
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to upsert position for {pos_data.get('symbol')}", e)
            raise

    def get_active_positions(self) -> List[Dict]:
        """Fetch all active positions."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM positions WHERE is_active = 1")
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            log_error("DATABASE", "Failed to fetch active positions", e)
            return []

    def deactivate_position(self, symbol: str):
        """Mark a position as inactive (typically after sale)."""
        try:
            with self._get_connection() as conn:
                conn.execute("UPDATE positions SET is_active = 0 WHERE symbol = ?", (symbol,))
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to deactivate position {symbol}", e)

    # --- Trade History Operations ---

    def log_trade(self, trade_data: Dict[str, Any]):
        """Log a completed trade to history."""
        query = """
        INSERT INTO trades (symbol, entry_date, entry_price, exit_date, exit_price, quantity, pnl, reason)
        VALUES (:symbol, :entry_date, :entry_price, :exit_date, :exit_price, :quantity, :pnl, :reason)
        """
        try:
            with self._get_connection() as conn:
                conn.execute(query, trade_data)
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to log trade for {trade_data.get('symbol')}", e)

    def log_daily_performance(self, perf_data: Dict[str, Any]):
        """Log daily performance summary."""
        query = """
        INSERT INTO daily_performance (date, starting_capital, ending_capital, trades_count, win_rate, pnl_percent)
        VALUES (:date, :starting_capital, :ending_capital, :trades_count, :win_rate, :pnl_percent)
        ON CONFLICT(date) DO UPDATE SET
            ending_capital = excluded.ending_capital,
            trades_count = excluded.trades_count,
            win_rate = excluded.win_rate,
            pnl_percent = excluded.pnl_percent
        """
        try:
            with self._get_connection() as conn:
                conn.execute(query, perf_data)
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to log daily performance for {perf_data.get('date')}", e)

    # --- Circuit Breaker Helpers ---

    def set_system_state(self, key: str, value: Any, table: str = "system_state"):
        """Set a persistent system state value."""
        try:
            with self._get_connection() as conn:
                conn.execute(f"""
                INSERT INTO {table} (key, value, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(key) DO UPDATE SET
                    value = excluded.value,
                    updated_at = CURRENT_TIMESTAMP
                """, (key, str(value)))
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to set system state {key} in {table}", e)

    def get_system_state(self, key: str, default: Any = None, table: str = "system_state") -> Any:
        """Get a persistent system state value."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(f"SELECT value FROM {table} WHERE key = ?", (key,))
                row = cursor.fetchone()
                return row['value'] if row else default
        except Exception as e:
            log_error("DATABASE", f"Failed to get system state {key} from {table}", e)
            return default

    def get_recent_trade_outcomes(self, limit: int = 5) -> List[float]:
        """Fetch PnL of last N trades to check for consecutive losses."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT pnl FROM trades ORDER BY exit_date DESC LIMIT ?", (limit,))
                return [row['pnl'] for row in cursor.fetchall() if row['pnl'] is not None]
        except Exception as e:
            log_error("DATABASE", "Failed to fetch trade outcomes", e)
            return []

    def log_parameter_change(self, name: str, old_val: Any, new_val: Any, reason: str):
        """Audit trail for adaptive parameter adjustments."""
        try:
            with self._get_connection() as conn:
                conn.execute("""
                INSERT INTO parameter_history (parameter_name, old_value, new_value, reason)
                VALUES (?, ?, ?, ?)
                """, (name, str(old_val), str(new_val), reason))
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to log parameter change for {name}", e)

    def get_recent_trades_data(self, limit: int = 20) -> List[Dict]:
        """Fetch full data for latest N trades for metric calculation."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT symbol, entry_date, entry_price, exit_date, exit_price, pnl, quantity 
                    FROM trades 
                    WHERE exit_date IS NOT NULL 
                    ORDER BY exit_date DESC LIMIT ?
                """, (limit,))
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            log_error("DATABASE", "Failed to fetch recent trades data", e)
            return []

    def save_performance_snapshot(self, metrics: Dict):
        """Save a snapshot of strategy performance."""
        try:
            with self._get_connection() as conn:
                conn.execute("""
                INSERT INTO strategy_performance (win_rate, profit_factor, avg_holding_days, avg_r_multiple, regime)
                VALUES (?, ?, ?, ?, ?)
                """, (
                    metrics.get('win_rate', 0),
                    metrics.get('profit_factor', 0),
                    metrics.get('avg_holding_days', 0),
                    metrics.get('avg_r_multiple', 0),
                    metrics.get('regime', 'UNKNOWN')
                ))
                conn.commit()
        except Exception as e:
            log_error("DATABASE", "Failed to save performance snapshot", e)

    # ==========================================================
    # PAPER TRADING HELPERS
    # ==========================================================

    def get_paper_positions(self) -> List[Dict]:
        """Fetch all virtual positions."""
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT * FROM paper_positions")
                return [dict(row) for row in cursor.fetchall()]
        except Exception as e:
            log_error("DATABASE", "Failed to fetch paper positions", e)
            return []

    def set_paper_position(self, pos_data: Dict):
        """Add or update a virtual position."""
        try:
            with self._get_connection() as conn:
                conn.execute("""
                INSERT OR REPLACE INTO paper_positions (symbol, entry_date, entry_price, quantity, current_price)
                VALUES (:symbol, :entry_date, :entry_price, :quantity, :current_price)
                """, pos_data)
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to set paper position for {pos_data.get('symbol')}", e)

    def remove_paper_position(self, symbol: str):
        """Remove a virtual position after closing."""
        try:
            with self._get_connection() as conn:
                conn.execute("DELETE FROM paper_positions WHERE symbol = ?", (symbol,))
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to remove paper position for {symbol}", e)

    def log_paper_trade(self, trade_data: Dict):
        """Log a completed virtual trade."""
        try:
            with self._get_connection() as conn:
                conn.execute("""
                INSERT INTO paper_trades (symbol, entry_date, entry_price, exit_date, exit_price, quantity, pnl, reason)
                VALUES (:symbol, :entry_date, :entry_price, :exit_date, :exit_price, :quantity, :pnl, :reason)
                """, trade_data)
                conn.commit()
        except Exception as e:
            log_error("DATABASE", f"Failed to log paper trade for {trade_data.get('symbol')}", e)

    def get_paper_balance(self) -> float:
        """Get virtual capital balance."""
        val = self.get_system_state("paper_balance", table="paper_system_state")
        return float(val) if val else config.PAPER_INITIAL_CAPITAL

    def set_paper_balance(self, balance: float):
        """Update virtual capital balance."""
        self.set_system_state("paper_balance", str(balance), table="paper_system_state")

    def get_trade_count_since(self, days: int = 1) -> int:
        """Count trades executed within the last N days."""
        since_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        try:
            with self._get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM trades WHERE entry_date >= ?", (since_date,))
                return cursor.fetchone()[0]
        except Exception as e:
            log_error("DATABASE", "Failed to count recent trades", e)
            return 0

    # --- Migration Logic ---

    def migrate_json_data(self, json_path: str):
        """Convert cache/positions_metadata.json into SQLite positions."""
        if not os.path.exists(json_path):
            trading_logger.info(f"⏭️ No JSON file found at {json_path}. Skipping migration.")
            return

        try:
            with open(json_path, 'r') as f:
                data = json.load(f)

            trading_logger.info(f"📦 Migrating {len(data)} items from JSON to SQLite...")
            
            for symbol, meta in data.items():
                # JSON only had 'peak', so we fill defaults for others
                self.upsert_position({
                    "symbol": symbol,
                    "entry_price": 0.0, # Unknown from JSON
                    "entry_date": datetime.now().strftime("%Y-%m-%d"),
                    "quantity": 0,
                    "peak_price": meta.get("peak", 0.0),
                    "current_atr": 0.0,
                    "stop_loss": 0.0
                })
            
            # Archive JSON
            shutil.move(json_path, json_path + ".bak")
            trading_logger.info("✅ Migration complete. JSON archived.")
            
        except Exception as e:
            log_error("DATABASE", "Migration from JSON failed", e)

# Singleton instance
db = DatabaseManager()
