"""
Configuration file for Automated Swing Trading Bot
Contains all trading strategy parameters and risk management settings
"""

from datetime import time

# ============================================================================
# TECHNICAL INDICATOR SETTINGS
# ============================================================================

SMA_PERIOD = 200  # Default SMA period
RSI_PERIOD = 14   # Default RSI period
RSI_OVERSOLD_THRESHOLD = 35 # Initial baseline
RSI_OVERBOUGHT_THRESHOLD = 75 # Initial baseline
LOOKBACK_DAYS = 365 # 1 year of data for ranking

# Buy Signal Refinement Filters
BUY_VOLUME_RATIO_MIN = 1.2
MAX_EMA_DISTANCE_PERCENT = 0.08
RSI_PULLBACK_DIP_THRESHOLD = 45
RSI_PULLBACK_LOOKBACK = 5
RSI_CROSSOVER_THRESHOLD = 50
FUNDAMENTAL_UPSIDE_MIN_PERCENT = 0.10

# ============================================================================
# PORTFOLIO RANKING PARAMETERS
# ============================================================================

# Weighted Scoring (Must sum to 1.0)
WEIGHT_TREND = 0.30       # Price vs SMA200
WEIGHT_MOMENTUM = 0.30    # 3-month return percentile
WEIGHT_RSI = 0.15         # RSI Normalization (50-70 range)
WEIGHT_VOLUME = 0.15      # Volume expansion
WEIGHT_VOLATILITY = 0.10  # Low volatility quality

# Ranking Settings
TOP_N_STOCKS = 3          # Select top 3 ranked stocks
MIN_SCORE_THRESHOLD = 65  # Tightened from 50 for higher conviction
EXPECTED_REWARD_MULT = 5.0 # Projected reward must be 5x fixed costs

# ============================================================================
# RISK MANAGEMENT SETTINGS (PORTFOLIO LEVEL)
# ============================================================================

# Position Sizing
RISK_PER_TRADE_PERCENT = 0.015  # Risk 1.5% of total capital per trade
MAX_PORTFOLIO_EXPOSURE = 0.80   # Cap total exposure at 80% of capital
MAX_CONCURRENT_TRADES = 3       # Portfolio trade limit (Tightened from 5)
MAX_POSITION_CAP_PERCENT = 0.25 # Max 25% capital per stock

# Market Regime Filter
MARKET_INDEX_SYMBOL = "^NSEI"   # Nifty 50 Index for regime filtering
REGIME_SMA_PERIOD = 200         # SMA period for index-level filter

# Trade Exits
# ATR Multipliers for professional exits
STOP_LOSS_ATR_MULT = 3.0    # Widened from 2.0 to increase holding time
TAKE_PROFIT_ATR_MULT = 7.0  # Widened from 5.0 for larger moves
TRAILING_SL_ATR_MULT = 2.5  # Dynamic trailing stop
MAX_ATR_PERCENT = 0.08      # Max daily ATR/Price ratio (8%)
BROKERAGE_BUFFER = 40.0     # Fixed buffer per trade (deprecated for new system, but kept for compat)

# Emergency Controls
MAX_DAILY_LOSS_PERCENT = 0.03   # Tightened from 5% to 3% daily loss kill switch

# Advanced Risk Monitoring (New)
MAX_SECTOR_EXPOSURE = 0.40      # Max 40% exposure per sector
MAX_CORRELATION_THRESHOLD = 0.70 # Reject entry if correlation > 0.70
MAX_CORRELATED_EXPOSURE = 0.60  # Max exposure to highly correlated clusters (>0.5)
VOLATILITY_SCALING_FACTOR = 0.30 # Scaling impact of volatility on size

# Fundamental Safety Filter
FUNDAMENTAL_FILTER_ENABLED = True  # Set False to bypass fundamental screening

# Circuit Breakers (New)
CONSECUTIVE_LOSS_LIMIT = 3
DRAWDOWN_WARNING_LEVEL = 0.10   # 10% Drawdown
DRAWDOWN_HALT_LEVEL = 0.15      # 15% Drawdown
MAX_DAILY_TRADES = 5
MAX_WEEKLY_TRADES = 20
MARKET_CRASH_THRESHOLD = 0.03   # 3% Drop (Pause Buying)
MARKET_EMERGENCY_THRESHOLD = 0.05 # 5% Drop (Emergency Exit)

# Multi-Timeframe Analysis (MTF)
MTF_ENABLED = True
MTF_MIN_SCORE = 70
WEEKLY_SMA_PERIOD = 10
H4_RSI_RECOVERY_THRESHOLD = 40
MT_H4_VOL_MULT = 1.2

# Strategy Configuration
ENABLED_STRATEGIES = [
    "TrendFollowing", "Breakout", "Reversal", "Momentum", 
    "Fibonacci", "Channel", "Gap", "Earnings", 
    "MACrossover", "VolumePrice"
]

# Adaptive Parameters (New)
ADAPTIVE_PARAMS_ENABLED = True
ADAPTATION_LOOKBACK_TRADES = 20
MIN_TRADES_BEFORE_ADAPTATION = 30
MAX_PARAMETER_CHANGE_PERCENT = 0.20
ADAPTATION_REVIEW_DAY = 6  # 6 = Sunday

# Paper Trading Simulation (New)
PAPER_INITIAL_CAPITAL = 1000000.0
PAPER_SLIPPAGE_RANGE = (0.001, 0.003)
PAPER_EXECUTION_DELAY_RANGE = (1, 5)

import os

# ============================================================================
# DATABASE SETTINGS
# ============================================================================
DB_PATH = "cache/trading_system.db"
DB_BACKUP_DIR = "cache/backups"
DB_POOL_SIZE = 5

# Corporate Event Filtering
EVENT_EXCLUSION_DAYS = 3    # Do not enter if event within 3 days
EVENT_EXIT_DAYS = 1         # Exit position 1 day before event
EVENTS_CACHE_PATH = "cache/corporate_events.json"
EVENTS_MANUAL_PATH = "cache/events_override.csv"

# MONITORING & ALERTS
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.getenv('TELEGRAM_CHAT_ID')

# API Key for WebSocket
ANGEL_API_KEY = os.getenv('ANGEL_API_KEY')
ANGEL_CLIENT_ID = os.getenv('ANGEL_CLIENT_ID')

ALERT_THRESHOLD_WARN_LOSS = 0.02 # 2% warning
ALERT_THRESHOLD_CRIT_LOSS = 0.03 # 3% critical (matches MAX_DAILY_LOSS_PERCENT)
HEARTBEAT_INTERVAL_MINS = 15
RECONCILIATION_INTERVAL_MINS = 60
PERFORMANCE_BASELINE_SHARPE = 1.5 # Example baseline from backtests

# ============================================================================
# MARKET PARAMETERS
# ============================================================================

# NSE Market Hours (IST)
MARKET_OPEN_TIME = time(9, 15)   # 09:15 AM
MARKET_CLOSE_TIME = time(15, 30)  # 03:30 PM

# Market Days (0 = Monday, 6 = Sunday)
TRADING_DAYS = [0, 1, 2, 3, 4]  # Monday to Friday

# ============================================================================
# DATA SETTINGS
# ============================================================================

# Stock Universe
UNIVERSE = "BROAD_MARKET"  # Trading universe (Nifty 500 + Microcaps)
USE_DYNAMIC_UNIVERSE = True # Expand to Nifty 500 dynamically
PREFERRED_INDEX = "Nifty 200" # Options: Nifty 50, Nifty 100, Nifty 200, Nifty 500

# Historical Data
LOOKBACK_PERIOD = "1y"  # Amount of historical data to fetch
DATA_INTERVAL = "1d"    # Daily candles

# ============================================================================
# API SETTINGS
# ============================================================================

# Angel One Exchange Codes
EXCHANGE = "NSE"
PRODUCT_TYPE = "DELIVERY"  # For swing trading (not intraday)
ORDER_TYPE_MARKET = "MARKET"
ORDER_TYPE_LIMIT = "LIMIT"

# ============================================================================
# LOGGING SETTINGS
# ============================================================================

LOG_DIR = "logs"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# ============================================================================
# STOCK UNIVERSE (BROAD MARKET - PROXY LIST)
# ============================================================================
# In a real expanded scenario, we would fetch this dynamically or use a CSV.
# For this implementation, we will use a broader list including some penny stocks.

NIFTY_BROAD_SYMBOLS = [
    # --- Penny/Small Cap Stocks (Examples) ---
    "SUZLON.NS", "IDEA.NS", "YESBANK.NS", "JPPOWER.NS", "RPOWER.NS",
    "IREDA.NS", "JIOFIN.NS", "TRIDENT.NS", "POLICYBZR.NS", #"ZOMATO.NS", (Token missing)
    "SOUTHBANK.NS", "UCOBANK.NS", "IOB.NS", "MAHABANK.NS", "CENTRALBK.NS",
    "NHPC.NS", "SJVN.NS", "IRFC.NS", "RVNL.NS", "NBCC.NS",
    
    # --- Nifty Midcap 100 (Selected High Volume) ---
    'BANDHANBNK.NS', 'FEDERALBNK.NS', 'IDFCFIRSTB.NS', 'AUROPHARMA.NS', 'BIOCON.NS',
    'LUPIN.NS', 'ALKEM.NS', 'GMRAIRPORT.NS', 'JUBLFOOD.NS', 'GODREJPROP.NS',
    'OBEROIRLTY.NS', 'PRESTIGE.NS', 'ASHOKLEY.NS', 'BHARATFORG.NS', 'MRF.NS', "BEL.NS",
    
    # --- Nifty 50 (Blue Chips) ---
    "RELIANCE.NS", "HDFCBANK.NS", "INFY.NS", "ITC.NS", "TCS.NS",
    "TATASTEEL.NS", "SBIN.NS",
    
    # Add more as needed or implement dynamic fetcher
]

# ============================================================================
# INSTRUMENT CACHE SETTINGS
# ============================================================================

INSTRUMENT_CACHE_DIR = "cache"
INSTRUMENT_CACHE_FILE = "instruments.json"
INSTRUMENT_CACHE_MAX_AGE_HOURS = 24  # Re-download instrument list after 24 hours

# ============================================================================
# LOOP / SCHEDULING SETTINGS
# ============================================================================

LOOP_INTERVAL_MINUTES = 15  # Default interval between scan/trade cycles

# ============================================================================
# DISPLAY SETTINGS
# ============================================================================

# Trade Alert Formatting
ALERT_WIDTH = 60
ALERT_BORDER = "━"
ALERT_EMOJI_BUY = "🎯"
ALERT_EMOJI_SELL = "💰"
ALERT_EMOJI_STOP = "🛑"
ALERT_EMOJI_CHECK = "✅"
ALERT_EMOJI_WARNING = "⚠️"


# End of file
