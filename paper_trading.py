"""
Paper Trading Module
Simulates live order execution with virtual capital and realistic slippage/delays.
"""

import time
import random
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple
import config
from database import db
from logger_config import trading_logger, log_error

class MockSmartApi:
    """Simulates SmartAPI for Paper Trading using yfinance"""
    def getCandleData(self, params):
        try:
            import yfinance as yf
            symbol = params['symboltoken'] # In paper mode, we might need to map this back or store symbol directly
            # Note: PaperTrader._get_symbol_token returns the symbol itself as fallback, which works here
            
            # yfinance needs .NS for NSE
            if not symbol.endswith('.NS') and not symbol.endswith('.BO'):
                symbol += '.NS'
                
            # Map interval
            interval_map = {
                "ONE_DAY": "1d",
                "ONE_HOUR": "1h",
                "ONE_MINUTE": "1m"
            }
            yf_interval = interval_map.get(params['interval'], "1d")
            
            # Fetch data
            df = yf.download(symbol, period="1y", interval=yf_interval, progress=False)
            
            if df.empty:
                return {"status": False, "message": "No data found", "data": None}
                
            # Format to match SmartAPI response
            data = []
            for index, row in df.iterrows():
                # Format: timestamp, open, high, low, close, volume
                entry = [
                    index.strftime("%Y-%m-%dT%H:%M:%S+05:30"),
                    float(row['Open']),
                    float(row['High']),
                    float(row['Low']),
                    float(row['Close']),
                    int(row['Volume'])
                ]
                data.append(entry)
                
            return {"status": True, "data": data}
        except Exception as e:
            trading_logger.error(f"PAPER_API_ERROR: {e}")
            return {"status": False, "message": str(e), "data": None}

class PaperTrader:
    """
    Virtual Trader that mirrors the live Trader's API.
    Used for safe testing with real data but virtual funds.
    """
    def __init__(self):
        self.client_id = "PAPER_BOT_01"
        self.api_key = "PAPER_MODE"
        self.auth_token = "PAPER_TOKEN"
        self.feed_token = "PAPER_FEED"
        
        # Mock SmartAPI for scanner compatibility
        self.smart_api = MockSmartApi()
        
        # Ensure virtual balance is initialized
        self.get_funds()

    def authenticate(self) -> bool:
        """Paper mode always authenticates."""
        trading_logger.info("🧪 Paper Mode: Virtual Authentication Successful.")
        return True

    def get_profile(self) -> Dict:
        return {"clientcode": self.client_id, "name": "Paper Account"}

    def get_positions(self) -> List[Dict]:
        """Fetch virtual positions from database."""
        return db.get_paper_positions()

    def get_funds(self) -> Dict:
        """Fetch virtual balance from database."""
        balance = db.get_paper_balance()
        return {"available_funds": balance}

    def place_order(self, symbol: str, quantity: int, order_type: str = "BUY", 
                    price: Optional[float] = None) -> Optional[str]:
        """
        Simulate order placement with slippage and delay.
        """
        try:
            # 1. Simulate Execution Latency
            delay = random.uniform(*config.PAPER_EXECUTION_DELAY_RANGE)
            trading_logger.info(f"⏳ Paper Mode: Simulating execution delay of {delay:.1f}s...")
            time.sleep(delay)

            # 2. Apply Realistic Slippage (0.1% to 0.3%)
            slippage_pct = random.uniform(*config.PAPER_SLIPPAGE_RANGE)
            execution_price = price if price else self._get_ltp(symbol)
            
            if not execution_price:
                trading_logger.error(f"❌ Paper Mode: Failed to get price for {symbol}")
                return None

            if order_type == "BUY":
                final_price = execution_price * (1 + slippage_pct)
            else:
                final_price = execution_price * (1 - slippage_pct)

            # 3. Virtual Transaction
            total_cost = final_price * quantity
            balance = db.get_paper_balance()

            if order_type == "BUY":
                if total_cost > balance:
                    trading_logger.error(f"❌ Paper Mode: Insufficient virtual funds (Need {total_cost:.2f}, Have {balance:.2f})")
                    return None
                
                # Update DB
                db.set_paper_balance(balance - total_cost)
                db.set_paper_position({
                    "symbol": symbol,
                    "entry_date": datetime.now().strftime("%Y-%m-%d"),
                    "entry_price": final_price,
                    "quantity": quantity,
                    "current_price": final_price
                })
            else:
                # Sell: Remove position and add funds
                # For sell, we need to find the entry price for P&L logging
                positions = self.get_positions()
                pos = next((p for p in positions if p['symbol'] == symbol), None)
                if not pos:
                    trading_logger.error(f"❌ Paper Mode: Cannot sell {symbol}, position not found.")
                    return None
                
                entry_price = pos['entry_price']
                pnl = (final_price - entry_price) * quantity
                
                db.set_paper_balance(balance + total_cost)
                db.remove_paper_position(symbol)
                
                # Log to paper_trades
                db.log_paper_trade({
                    "symbol": symbol,
                    "entry_date": pos['entry_date'],
                    "entry_price": entry_price,
                    "exit_date": datetime.now().strftime("%Y-%m-%d"),
                    "exit_price": final_price,
                    "quantity": quantity,
                    "pnl": pnl,
                    "reason": "Paper Exit"
                })

            order_id = f"PAPER_{int(time.time())}"
            trading_logger.info(f"✅ Paper Mode: {order_type} {symbol} Executed @ ₹{final_price:.2f} (Slippage: {slippage_pct*100:.2f}%)")
            return order_id

        except Exception as e:
            log_error("PAPER_ORDER", f"Simulated order failed for {symbol}", e)
            return None

    def close_all_positions(self) -> int:
        positions = self.get_positions()
        count = 0
        for pos in positions:
            if self.place_order(pos['symbol'], pos['quantity'], "SELL"):
                count += 1
        return count

    def get_portfolio_value(self) -> float:
        balance = db.get_paper_balance()
        positions = self.get_positions()
        pos_value = sum(p['quantity'] * p['current_price'] for p in positions)
        return balance + pos_value

    def _get_ltp(self, symbol: str) -> Optional[float]:
        """Fetch real price for virtual execution."""
        try:
            # We use yfinance as a price proxy for paper execution to avoid needing API tokens if not available
            # though locally we might have them.
            import yfinance as yf
            ticker = yf.Ticker(symbol)
            df = ticker.history(period="1d")
            if not df.empty:
                return float(df['Close'].iloc[-1])
        except:
            pass
        return None

    def get_live_quote(self, symbol: str) -> Optional[Dict]:
        """Fetch real-time quote via yfinance (Paper Mode Fallback)"""
        price = self._get_ltp(symbol)
        if price:
            return {"ltp": price, "symbol": symbol}
        return None

    def _get_symbol_token(self, s): return s # Placeholder
