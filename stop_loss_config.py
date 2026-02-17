"""
Stop Loss Configuration - Parameters for multi-level exit logic
"""

SUPPORT_LOOKBACK_DAYS = 20
TIME_DECAY_START_DAY = 10
TIME_DECAY_RATE = 0.02 # 2% tightening per day
PARTIAL_PROFIT_TRIGGER = 0.07 # 7% profit
PARTIAL_PROFIT_LOCK = 0.05    # Lock in 5% profit
EMA_FAST_PERIOD = 5
RSI_OVERSOLD_THRESHOLD = 30
