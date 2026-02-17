from typing import List
from .base_strategy import BaseStrategy
from .trend_following import TrendFollowingStrategy
from .breakout import BreakoutStrategy
from .reversal import ReversalStrategy
from .momentum import MomentumStrategy
from .fibonacci import FibonacciStrategy
from .channel import ChannelStrategy
from .gap import GapStrategy
from .earnings import EarningsStrategy
from .ma_crossover import MACrossoverStrategy
from .volume_price import VolumePriceStrategy
import config

def get_enabled_strategies() -> List[BaseStrategy]:
    """
    Factory to return initialized strategy instances based on config.
    """
    all_strategies = [
        TrendFollowingStrategy(),
        BreakoutStrategy(),
        ReversalStrategy(),
        MomentumStrategy(),
        FibonacciStrategy(),
        ChannelStrategy(),
        GapStrategy(),
        EarningsStrategy(),
        MACrossoverStrategy(),
        VolumePriceStrategy()
    ]
    
    # Filter based on config if needed, for now enable all
    # active = [s for s in all_strategies if s.name in config.ENABLED_STRATEGIES]
    return all_strategies
