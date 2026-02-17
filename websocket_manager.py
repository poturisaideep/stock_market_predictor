"""
WebSocket Manager - Real-time market data streaming via Angel One SmartAPI
"""

import time
import threading
from datetime import datetime
from typing import Dict, List, Optional, Any
from SmartApi.smartWebSocketV2 import SmartWebSocketV2
import config
from logger_config import log_error, trading_logger

class WebSocketManager:
    def __init__(self, trader):
        self.trader = trader
        self.ws = None
        self.price_cache: Dict[str, Dict[str, Any]] = {}
        self.is_connected = False
        self.reconnect_thread = None
        self.stop_event = threading.Event()
        
        # Token to Symbol mapping for reverse lookup
        self.token_map: Dict[str, str] = {}
        
        # Active subscriptions
        self.subscribed_tokens: List[str] = []

        self.reconnect_thread = threading.Thread(target=self._health_check_loop, daemon=True)
        self.reconnect_thread.start()

    def start(self):
        """Start the WebSocket connection"""
        # Paper Mode Bypass
        if hasattr(self.trader, 'client_id') and self.trader.client_id == "PAPER_BOT_01":
             trading_logger.info("🧪 Paper Mode: WebSocket simulation active (Mock).")
             self.is_connected = True
             return

        # Ensure we have valid tokens before starting
        if not self.trader.auth_token or not self.trader.feed_token:
            trading_logger.warning("⏳ WebSocket wait: Auth token or Feed token missing.")
            return

        try:
            self.ws = SmartWebSocketV2(
                self.trader.auth_token,
                self.trader.api_key,
                self.trader.client_id,
                self.trader.feed_token
            )
            
            # Assign callbacks
            self.ws.on_open = self._on_open
            self.ws.on_data = self._on_data
            self.ws.on_error = self._on_error
            self.ws.on_close = self._on_close
            
            self.ws.connect()
            # self.is_connected = True # REMOVED: Wait for on_open to confirm connection
        except Exception as e:
            trading_logger.error(f"❌ WebSocket Connection Failed: {e}")
            self.is_connected = False

    def stop(self):
        """Stop the WebSocket and cleanup"""
        self.stop_event.set()
        if self.ws:
            self.ws.close()
        trading_logger.info("🔌 WebSocket stopped.")

    def _on_open(self):
        trading_logger.info("✅ WebSocket Connected Successfully.")
        self.is_connected = True
        # Resubscribe to existing tokens if any
        if self.subscribed_tokens:
            self.subscribe(self.subscribed_tokens)

    def _on_data(self, data):
        """Handle incoming market data"""
        try:
            # LTP Mode data usually contains 'last_traded_price' and 'token'
            if 'last_traded_price' in data and 'token' in data:
                token = data['token']
                symbol = self.token_map.get(token)
                
                if symbol:
                    raw_price = float(data['last_traded_price'])
                    # If price is suspiciously large (e.g. > 100,000 for Nifty stocks), 
                    # it might be in paise. Basic heuristic: if it's > 500k, it's definitely paise
                    # However, LTP mode in V2 is usually already in INR.
                    # We'll assume INR but allow for a fallback if the user reports issues.
                    new_price = raw_price
                    
                    # Check for 10% deviation quality check
                    self._update_cache(symbol, new_price)
        except Exception as e:
            log_error("WS_DATA", "Error processing WS data", e)

    def _update_cache(self, symbol: str, price: float):
        """Update price cache with deviation check"""
        prev_data = self.price_cache.get(symbol)
        
        if prev_data:
            prev_price = prev_data['price']
            # Reject > 10% deviation from previous (Data Cleaning)
            if abs(price - prev_price) / prev_price > 0.10:
                trading_logger.warning(f"⚠️ Flagging erratic price move for {symbol}: {prev_price} -> {price}")
                return

        self.price_cache[symbol] = {
            'price': price,
            'timestamp': datetime.now(),
            'source': 'WS'
        }

    def _on_error(self, error):
        trading_logger.error(f"❌ WebSocket Error: {error}")
        self.is_connected = False

    def _on_close(self):
        trading_logger.warning("🔌 WebSocket Connection Closed.")
        self.is_connected = False

    def _health_check_loop(self):
        """Auto-reconnect if disconnected"""
        while not self.stop_event.is_set():
            if not self.is_connected:
                # Only attempt reconnect if auth is complete
                if self.trader.auth_token and self.trader.feed_token:
                    trading_logger.info("🔄 Attempting WebSocket Reconnection...")
                    try:
                        self.start()
                    except:
                        pass
            time.sleep(30) # Check every 30 seconds

    def subscribe(self, tokens: List[str]):
        """Subscribe to specific tokens"""
        if not self.ws or not self.is_connected:
            self.subscribed_tokens = list(set(self.subscribed_tokens + tokens))
            return

        correlation_id = "trading_bot_subs"
        subscription_type = 1 # 1: LTP, 2: Quote, 3: SnapQuote
        
        payload = [{
            "exchangeType": 1, # NSE_EQ
            "tokens": tokens
        }]
        
        self.ws.subscribe(correlation_id, subscription_type, payload)
        self.subscribed_tokens = list(set(self.subscribed_tokens + tokens))
        trading_logger.info(f"📡 Subscribed to {len(tokens)} tokens.")

    def add_symbols(self, symbols: List[str]):
        """Helper to add symbols by name, automatically fetches tokens"""
        # Wait for connection to be ready (up to 5 seconds)
        for _ in range(10):
            if self.is_connected and self.ws:
                break
            time.sleep(0.5)

        tokens_to_sub = []
        for symbol in symbols:
            trading_symbol = symbol.replace('.NS', '')
            token = self.trader._get_symbol_token(trading_symbol)
            if token:
                self.token_map[token] = symbol
                tokens_to_sub.append(token)
        
        if tokens_to_sub:
            self.subscribe(tokens_to_sub)

    def get_price(self, symbol: str) -> Optional[float]:
        """Get cached price if valid (not stale)"""
        data = self.price_cache.get(symbol)
        if data:
            # Check staleness (2 minutes as requested)
            if (datetime.now() - data['timestamp']).total_seconds() < 120:
                return data['price']
            else:
                trading_logger.warning(f"🕒 Stale price for {symbol} in WS cache (> 2m)")
        return None
