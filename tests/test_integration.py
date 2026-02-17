
import pytest
from unittest.mock import MagicMock, patch
from main import TradingBot
import config

@pytest.fixture
def bot():
    # Use paper mode for safety
    bot = TradingBot(paper_mode=True)
    # Mock internal components
    bot.trader = MagicMock()
    bot.scanner = MagicMock()
    bot.ws_manager = MagicMock()
    return bot

def test_execute_buy_flow(bot):
    # Setup Signal
    signal = {
        "symbol": "WINNER.NS", "price": 100, "atr": 2, "score": 85,
        "sector": "Bank", "beta": 1.1, "avg_volume": 1000000
    }
    
    # Setup Portfolio State
    bot.trader.get_portfolio_value.return_value = 100000
    bot.trader.get_positions.return_value = [] # No current positions
    
    # Mock User Approval (Auto-approve)
    with patch('main.get_user_confirmation', return_value=True):
        # Execute
        result = bot.execute_buy(signal, 100000, 0)
        
        # Verify
        assert result == True
        # Check order placement
        bot.trader.place_order.assert_called_once()
        args = bot.trader.place_order.call_args[1]
        assert args['symbol'] == "WINNER.NS"
        assert args['order_type'] == "BUY"

def test_execute_sell_flow(bot):
    # Setup Signal
    signal = {
        "symbol": "LOSER.NS", "quantity": 50, "price": 90, 
        "entry_price": 100, "reason": "Stop Loss", "pnl": -500,
        "pnl_percent": -10.0
    }
    
    # Mock User Approval
    with patch('main.get_user_confirmation', return_value=True):
        # Execute
        result = bot.execute_sell(signal)
        
        assert result == True
        # Paper mode uses close_position logic internally or place_order("SELL") depending on implementation
        # In main.py: if hasattr(self.trader, 'close_position') ...
        # Since we mocked trader, we verify place_order is called if close_position isn't present
        # OR verify close_position if we added it to mock
        
        # Checking main.py: it calls place_order(..., "SELL") if close_position fails/missing
        # Ideally we should verify one of them.
        assert bot.trader.place_order.called or bot.trader.close_position.called

def test_emergency_kill_switch_trigger(bot):
    # Simulate heavy daily loss
    bot.starting_balance = 100000
    bot.trader.get_portfolio_value.return_value = 90000 # 10% loss (> 3% limit)
    
    # Mock positions to close
    bot.trader.get_positions.return_value = [
        {"symbol": "A.NS", "quantity": 10},
        {"symbol": "B.NS", "quantity": 10}
    ]
    bot.trader.close_all_positions.return_value = 2
    
    # Run check
    triggered = bot.check_emergency_exit()
    
    assert triggered == True
    bot.trader.close_all_positions.assert_called_once()
