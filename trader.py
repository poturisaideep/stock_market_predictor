"""
Trader Module - Angel One SmartAPI Integration
Handles authentication, order placement, and position management
"""

import os
import time
from typing import Dict, List, Optional
from datetime import datetime
import pyotp
from SmartApi import SmartConnect
from dotenv import load_dotenv
import config
from logger_config import log_trade, log_error, trading_logger


class AngelSmartConnect(SmartConnect):
    """
    Extended SmartConnect class to support TOTP in generateSession
    and fix other v1.3.0 compatibility issues.
    """
    def generateSession(self, clientCode, password, totp):
        params = {
            "clientcode": clientCode,
            "password": password,
            "totp": totp
        }
        loginResultObject = self._postRequest("api.login", params)
        
        if loginResultObject['status'] == True:
            jwtToken = loginResultObject['data']['jwtToken']
            self.setAccessToken(jwtToken)
            refreshToken = loginResultObject['data']['refreshToken']
            feedToken = loginResultObject['data']['feedToken']
            self.setRefreshToken(refreshToken)
            self.setFeedToken(feedToken)
            user = self.getProfile(refreshToken)
            
            id = user['data']['clientcode']
            self.setUserId(id)
            user['data']['jwtToken'] = "Bearer " + jwtToken
            user['data']['refreshToken'] = refreshToken
            user['data']['feedToken'] = feedToken
            
            return user
        else:
            return loginResultObject

    def getfeedToken(self):
        # Fallback if the parent class doesn't have this or if it's renamed
        if hasattr(super(), 'getfeedToken'):
            return super().getfeedToken()
        return self.feed_token


class Trader:
    """
    Handles all interactions with Angel One SmartAPI
    """
    
    def __init__(self):
        """Initialize trader and load credentials"""
        load_dotenv()
        
        self.client_id = os.getenv('ANGEL_CLIENT_ID')
        self.api_key = os.getenv('ANGEL_API_KEY')
        self.password = os.getenv('ANGEL_PASSWORD')
        self.totp_secret = os.getenv('ANGEL_TOTP_SECRET')
        
        self.smart_api = None
        self.auth_token = None
        self.feed_token = None
        self.refresh_token = None
        
        # Validate credentials
        if not all([self.client_id, self.api_key, self.password, self.totp_secret]):
            raise ValueError("Missing Angel One credentials in .env file")
    
    def authenticate(self) -> bool:
        """
        Authenticate with Angel One SmartAPI
        
        Returns:
            True if authentication successful
        """
        try:
            # Initialize SmartAPI with our custom subclass
            self.smart_api = AngelSmartConnect(api_key=self.api_key)
            
            # Generate TOTP
            totp = pyotp.TOTP(self.totp_secret).now()
            
            # Login using our overridden method that accepts TOTP
            data = self.smart_api.generateSession(
                clientCode=self.client_id,
                password=self.password,
                totp=totp
            )
            
            if data and data.get('status'):
                self.auth_token = data['data'].get('jwtToken')
                self.feed_token = self.smart_api.getfeedToken()
                self.refresh_token = data['data'].get('refreshToken')
                
                trading_logger.info(f"✅ Authenticated successfully with Angel One (Client: {self.client_id})")
                return True
            else:
                error_msg = data.get('message', 'Unknown error') if data else 'No response'
                log_error("AUTH", f"Authentication failed: {error_msg}")
                return False
                
        except Exception as e:
            log_error("AUTH", "Failed to authenticate with Angel One", e)
            return False
    
    def _call_api_with_retry(self, api_func, *args, max_retries=3, initial_delay=1):
        """
        Helper to call API with retry logic for rate limits.
        """
        for attempt in range(max_retries):
            try:
                response = api_func(*args)
                return response
            except Exception as e:
                err_msg = str(e)
                if "exceeding access rate" in err_msg.lower() or "access denied" in err_msg.lower():
                    delay = initial_delay * (2 ** attempt)
                    trading_logger.warning(f"RATE_LIMIT | Access rate exceeded. Retrying in {delay}s... (Attempt {attempt+1}/{max_retries})")
                    time.sleep(delay)
                    continue
                raise e
        return None

    def get_profile(self) -> Optional[Dict]:
        """
        Get user profile information
        
        Returns:
            Profile data or None
        """
        try:
            response = self._call_api_with_retry(self.smart_api.getProfile, self.refresh_token)
            if response and response['status']:
                return response['data']
            return None
        except Exception as e:
            log_error("PROFILE", "Failed to fetch profile", e)
            return None
    
    def get_positions(self) -> List[Dict]:
        """
        Get current open positions
        
        Returns:
            List of position dictionaries
        """
        try:
            response = self._call_api_with_retry(self.smart_api.position)
            
            if not response or not response.get('status'):
                return []
            
            positions = []
            raw_positions = response.get('data', [])
            if raw_positions is None:
                raw_positions = []
            
            for pos in raw_positions:
                # Filter for delivery positions with non-zero quantity
                if pos.get('producttype') == config.PRODUCT_TYPE and int(pos.get('netqty', 0)) > 0:
                    positions.append({
                        'symbol': pos['tradingsymbol'] + '.NS',  # Add .NS suffix for yfinance
                        'quantity': int(pos['netqty']),
                        'entry_price': float(pos['averageprice']),
                        'current_price': float(pos['ltp']),
                        'pnl': float(pos.get('pnl', 0))
                    })
            
            return positions
            
        except Exception as e:
            log_error("POSITIONS", "Failed to fetch positions", e)
            return []

    def get_live_quote(self, symbol: str) -> Optional[Dict]:
        """
        Fetch real-time quote via Angel One HTTP API (Tier 2 Fallback)
        """
        try:
            trading_symbol = symbol.replace('.NS', '')
            token = self._get_symbol_token(trading_symbol)
            
            if not token:
                return None
                
            response = self._call_api_with_retry(
                self.smart_api.getLtpData,
                config.EXCHANGE,
                trading_symbol,
                token
            )
            
            if response and response.get('status'):
                return response['data']
            return None
        except Exception as e:
            log_error("QUOTE", f"Failed to fetch HTTP quote for {symbol}", e)
            return None
    
    def get_funds(self) -> Optional[Dict]:
        """
        Get available funds/margin
        
        Returns:
            Dictionary with fund details or None
        """
        try:
            response = self._call_api_with_retry(self.smart_api.rmsLimit)
            
            if not response or not response.get('status'):
                return None
            
            data = response.get('data', {})
            if data:
                return data
            
            return None
            
        except Exception as e:
            log_error("FUNDS", "Failed to fetch available funds", e)
            return None
    
    def place_order(self, symbol: str, quantity: int, order_type: str = "BUY", 
                   price: Optional[float] = None) -> Optional[str]:
        """
        Place an order on Angel One
        
        Args:
            symbol: Stock symbol (without .NS suffix)
            quantity: Number of shares
            order_type: 'BUY' or 'SELL'
            price: Limit price (None for market order)
            
        Returns:
            Order ID if successful, None otherwise
        """
        try:
            # Remove .NS suffix if present
            trading_symbol = symbol.replace('.NS', '')
            
            # Prepare order parameters
            order_params = {
                "variety": "NORMAL",
                "tradingsymbol": trading_symbol,
                "symboltoken": self._get_symbol_token(trading_symbol),
                "transactiontype": order_type,
                "exchange": config.EXCHANGE,
                "ordertype": "LIMIT" if price else "MARKET",
                "producttype": config.PRODUCT_TYPE,
                "duration": "DAY",
                "quantity": str(quantity)
            }
            
            if price:
                order_params["price"] = str(price)
            
            # Place order
            response = self.smart_api.placeOrder(order_params)
            
            if response and response.get('status'):
                order_id = response['data']['orderid']
                actual_price = price if price else "MARKET"
                log_trade(order_type, symbol, quantity, actual_price, order_id)
                return order_id
            else:
                error_msg = response.get('message', 'Unknown error') if response else 'No response'
                log_error("ORDER", f"Order placement failed for {symbol}: {error_msg}")
                return None
                
        except Exception as e:
            log_error("ORDER", f"Failed to place {order_type} order for {symbol}", e)
            return None
    
    def _get_symbol_token(self, symbol: str) -> str:
        """
        Get symbol token for a trading symbol from Angel One instrument list.
        
        Args:
            symbol: Trading symbol (without .NS suffix)
            
        Returns:
            Symbol token string, or the symbol itself as fallback
        """
        try:
            from instruments import get_token
            
            token = get_token(symbol, exchange=config.EXCHANGE)
            if token:
                return token
            
            trading_logger.warning(f"⚠️  Token not found for {symbol}, using symbol as fallback")
            return symbol
            
        except Exception as e:
            log_error("TOKEN", f"Failed to get token for {symbol}", e)
            return symbol
    
    def close_position(self, position: Dict) -> bool:
        """
        Close an open position
        
        Args:
            position: Position dictionary with symbol and quantity
            
        Returns:
            True if order placed successfully
        """
        symbol = position['symbol']
        quantity = position['quantity']
        
        order_id = self.place_order(symbol, quantity, "SELL")
        return order_id is not None
    
    def close_all_positions(self) -> int:
        """
        Close all open positions (Emergency Kill Switch)
        
        Returns:
            Number of positions closed
        """
        positions = self.get_positions()
        closed_count = 0
        
        trading_logger.warning(f"🚨 EMERGENCY: Closing all {len(positions)} position(s)")
        
        for position in positions:
            if self.close_position(position):
                closed_count += 1
                trading_logger.info(f"   Closed: {position['symbol']}")
        
        return closed_count
    
    def get_portfolio_value(self) -> float:
        """
        Calculate total portfolio value (cash + positions)
        
        Returns:
            Total portfolio value
        """
        try:
            # Get available funds
            funds_dict = self.get_funds()
            funds = funds_dict.get('available_funds', 0) if isinstance(funds_dict, dict) else 0
            
            # Get positions value
            positions = self.get_positions()
            positions_value = sum(
                float(pos['quantity']) * float(pos['current_price'])
                for pos in positions
            )
            
            total = funds + positions_value
            return total
            
        except Exception as e:
            log_error("PORTFOLIO", "Failed to calculate portfolio value", e)
            return 0.0
