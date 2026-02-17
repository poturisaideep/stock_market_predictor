"""
Instruments Module - Angel One Instrument List Management
Downloads, caches, and queries the Angel One instrument master list
for symbol-to-token mapping required by the SmartAPI.
"""

import os
import json
import time
from datetime import datetime, timedelta
from typing import Optional, Dict
import requests

import config
from logger_config import log_error, trading_logger


# Angel One OpenAPI instrument list endpoint
INSTRUMENT_LIST_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"


def _get_cache_path() -> str:
    """Get the full path to the instrument cache file."""
    os.makedirs(config.INSTRUMENT_CACHE_DIR, exist_ok=True)
    return os.path.join(config.INSTRUMENT_CACHE_DIR, config.INSTRUMENT_CACHE_FILE)


def _is_cache_valid() -> bool:
    """
    Check if the cached instrument file is still valid (not older than max age).
    
    Returns:
        True if cache exists and is within the max age threshold.
    """
    cache_path = _get_cache_path()
    
    if not os.path.exists(cache_path):
        return False
    
    try:
        modified_time = os.path.getmtime(cache_path)
        age_hours = (time.time() - modified_time) / 3600
        return age_hours < config.INSTRUMENT_CACHE_MAX_AGE_HOURS
    except OSError:
        return False


def download_instruments() -> bool:
    """
    Download the full instrument list from Angel One and cache it locally.
    
    Returns:
        True if download and cache succeeded.
    """
    try:
        trading_logger.info("📥 Downloading Angel One instrument list...")
        
        response = requests.get(INSTRUMENT_LIST_URL, timeout=60)
        response.raise_for_status()
        
        instruments = response.json()
        
        if not instruments or not isinstance(instruments, list):
            log_error("INSTRUMENTS", "Downloaded instrument list is empty or invalid")
            return False
        
        # Save to cache
        cache_path = _get_cache_path()
        with open(cache_path, 'w') as f:
            json.dump(instruments, f)
        
        trading_logger.info(f"✅ Cached {len(instruments)} instruments to {cache_path}")
        return True
        
    except requests.exceptions.RequestException as e:
        log_error("INSTRUMENTS", "Failed to download instrument list", e)
        return False
    except (json.JSONDecodeError, ValueError) as e:
        log_error("INSTRUMENTS", "Failed to parse instrument list JSON", e)
        return False


def _load_cache() -> Optional[list]:
    """
    Load the cached instrument list from disk.
    
    Returns:
        List of instrument dicts or None.
    """
    cache_path = _get_cache_path()
    
    if not os.path.exists(cache_path):
        return None
    
    try:
        with open(cache_path, 'r') as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        log_error("INSTRUMENTS", "Failed to load instrument cache", e)
        return None


def ensure_instruments_loaded() -> bool:
    """
    Ensure the instrument list is downloaded and cached.
    Downloads fresh data if cache is missing or expired.
    
    Returns:
        True if instruments are available.
    """
    if _is_cache_valid():
        return True
    return download_instruments()


def get_token(symbol: str, exchange: str = "NSE") -> Optional[str]:
    """
    Look up the Angel One symbol token for a given trading symbol.
    
    Args:
        symbol: Trading symbol without exchange suffix (e.g., 'INFY', not 'INFY.NS')
        exchange: Exchange code (default: 'NSE')
        
    Returns:
        Symbol token string, or None if not found.
    """
    # Ensure cache is loaded
    if not ensure_instruments_loaded():
        log_error("INSTRUMENTS", f"Cannot look up token for {symbol} — no instrument data")
        return None
    
    instruments = _load_cache()
    if instruments is None:
        return None
    
    # Search for matching symbol + exchange
    # Angel One fields: "symbol", "token", "exch_seg"
    for inst in instruments:
        if (inst.get("symbol", "").upper() == symbol.upper() and
                inst.get("exch_seg", "").upper() == exchange.upper()):
            return inst.get("token")
    
    # Try partial match: some symbols have suffixes like '-EQ'
    symbol_eq = f"{symbol.upper()}-EQ"
    for inst in instruments:
        if (inst.get("symbol", "").upper() == symbol_eq and
                inst.get("exch_seg", "").upper() == exchange.upper()):
            return inst.get("token")
    
    # Fallback: try matching just the 'name' field
    for inst in instruments:
        if (inst.get("name", "").upper() == symbol.upper() and
                inst.get("exch_seg", "").upper() == exchange.upper()):
            return inst.get("token")
    
    log_error("INSTRUMENTS", f"Token not found for {symbol} on {exchange}")
    return None
