"""
Corporate Events Module - Tracks Earnings, Dividends, and Board Meetings
Prevents trading during high-volatility periods.
"""

import os
import json
import pandas as pd
import yfinance as yf
from datetime import datetime, date, timedelta
from typing import Dict, List, Optional, Any
import config
from logger_config import log_error, trading_logger

class EventManager:
    def __init__(self):
        self.cache_path = config.EVENTS_CACHE_PATH
        self.manual_path = config.EVENTS_MANUAL_PATH
        self.events_cache: Dict[str, str] = {} # symbol -> next_event_date (YYYY-MM-DD)
        
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        self._load_cache()

    def _load_cache(self):
        """Load events from local JSON cache."""
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, 'r') as f:
                    data = json.load(f)
                    # Check if cache is from today
                    cache_date = data.get("cache_date")
                    if cache_date == datetime.now().strftime("%Y-%m-%d"):
                        self.events_cache = data.get("events", {})
                        trading_logger.info(f"📅 Loaded {len(self.events_cache)} corporate events from cache.")
                    else:
                        trading_logger.info("📅 Event cache is stale. Will refresh on demand.")
            except Exception as e:
                log_error("EVENTS", "Failed to load events cache", e)

    def _save_cache(self):
        """Save events to local JSON cache."""
        try:
            data = {
                "cache_date": datetime.now().strftime("%Y-%m-%d"),
                "events": self.events_cache
            }
            with open(self.cache_path, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            log_error("EVENTS", "Failed to save events cache", e)

    def fetch_event_date(self, symbol: str) -> Optional[date]:
        """Fetch next important event date for a symbol."""
        # 1. Check Manual Override first
        manual_date = self._check_manual_override(symbol)
        if manual_date:
            return manual_date

        # 2. Check Cache
        if symbol in self.events_cache:
            try:
                return datetime.strptime(self.events_cache[symbol], "%Y-%m-%d").date()
            except:
                pass

        # 3. Fetch from yfinance (API)
        try:
            ticker = yf.Ticker(symbol)
            calendar = ticker.calendar
            
            event_date = None
            if calendar and 'Earnings Date' in calendar:
                dates = calendar['Earnings Date']
                if isinstance(dates, list) and len(dates) > 0:
                    event_date = dates[0]
            
            # If no earnings, check ex-dividend (also a volatility event)
            if not event_date and calendar and 'Ex-Dividend Date' in calendar:
                event_date = calendar['Ex-Dividend Date']

            if event_date:
                # yfinance calendar dates can be datetime.date or strings
                if isinstance(event_date, str):
                    event_date = datetime.strptime(event_date, "%Y-%m-%d").date()
                
                self.events_cache[symbol] = event_date.strftime("%Y-%m-%d")
                self._save_cache()
                return event_date

        except Exception as e:
            # log_error("EVENTS_FETCH", f"Failed to fetch events for {symbol}", e)
            pass

        return None

    def _check_manual_override(self, symbol: str) -> Optional[date]:
        """Check manual CSV for event overrides."""
        if not os.path.exists(self.manual_path):
            return None
        
        try:
            df = pd.read_csv(self.manual_path)
            # Schema: symbol, date (YYYY-MM-DD), event_type
            match = df[df['symbol'] == symbol]
            if not match.empty:
                date_str = match.iloc[0]['date']
                return datetime.strptime(date_str, "%Y-%m-%d").date()
        except:
            pass
        return None

    def is_safe_to_trade(self, symbol: str, buffer_days: int = config.EVENT_EXCLUSION_DAYS) -> bool:
        """
        Check if it's safe to enter a new position.
        Returns False if an event is within buffer_days ahead.
        """
        event_date = self.fetch_event_date(symbol)
        if not event_date:
            return True # Assume safe if no data
        
        today = date.today()
        days_to_event = (event_date - today).days
        
        if 0 <= days_to_event <= buffer_days:
            trading_logger.warning(f"🎰 High Risk: {symbol} has an event on {event_date} ({days_to_event} days away). Entry blocked.")
            return False
            
        return True

    def needs_event_exit(self, symbol: str) -> bool:
        """
        Check if an existing position should be closed due to an upcoming event.
        """
        event_date = self.fetch_event_date(symbol)
        if not event_date:
            return False
            
        today = date.today()
        days_to_event = (event_date - today).days
        
        # Exit if event is tomorrow or today
        if 0 <= days_to_event <= config.EVENT_EXIT_DAYS:
            return True
            
        return False

# Singleton
event_manager = EventManager()
