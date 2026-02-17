"""
Logging configuration for Automated Swing Trading Bot
Sets up comprehensive logging for trades, signals, and errors
"""

import logging
import os
from datetime import datetime
from config import LOG_DIR, LOG_FORMAT, LOG_DATE_FORMAT


def setup_logger(name, log_file, level=logging.INFO):
    """
    Set up a logger with both file and console handlers
    
    Args:
        name: Logger name
        log_file: Path to log file
        level: Logging level
        
    Returns:
        Configured logger instance
    """
    # Create logs directory if it doesn't exist
    os.makedirs(LOG_DIR, exist_ok=True)
    
    # Create formatter
    formatter = logging.Formatter(LOG_FORMAT, datefmt=LOG_DATE_FORMAT)
    
    # File handler
    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(formatter)
    
    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    
    # Create logger
    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    # Prevent duplicate logs
    logger.propagate = False
    
    return logger


def get_loggers():
    """
    Initialize and return all loggers for the trading bot
    
    Returns:
        Dictionary of loggers for different purposes
    """
    today = datetime.now().strftime("%Y-%m-%d")
    
    loggers = {
        'trading': setup_logger(
            'trading',
            os.path.join(LOG_DIR, f'trading_{today}.log'),
            logging.INFO
        ),
        'signals': setup_logger(
            'signals',
            os.path.join(LOG_DIR, f'signals_{today}.log'),
            logging.INFO
        ),
        'errors': setup_logger(
            'errors',
            os.path.join(LOG_DIR, f'errors_{today}.log'),
            logging.ERROR
        )
    }
    
    return loggers


# Initialize loggers
loggers = get_loggers()

# Export specific loggers
trading_logger = loggers['trading']
signals_logger = loggers['signals']
errors_logger = loggers['errors']


def log_signal(signal_type, symbol, price, indicators, reason):
    """
    Log a trading signal with all relevant details
    
    Args:
        signal_type: 'BUY' or 'SELL'
        symbol: Stock symbol
        price: Current price
        indicators: Dictionary of technical indicators
        reason: Reason for the signal
    """
    msg = f"{signal_type} SIGNAL | {symbol} @ ₹{price:.2f} | {reason}"
    for key, value in indicators.items():
        msg += f" | {key}: {value}"
    signals_logger.info(msg)


def log_trade(action, symbol, quantity, price, order_id=None):
    """
    Log a trade execution
    
    Args:
        action: 'BUY' or 'SELL'
        symbol: Stock symbol
        quantity: Number of shares
        price: Execution price (float or "MARKET" string)
        order_id: Angel One order ID
    """
    if isinstance(price, (int, float)):
        price_str = f"₹{price:.2f}"
    else:
        price_str = str(price)
    msg = f"{action} EXECUTED | {symbol} | Qty: {quantity} @ {price_str}"
    if order_id:
        msg += f" | Order ID: {order_id}"
    trading_logger.info(msg)


def log_position_update(symbol, entry_price, current_price, pnl_percent, status):
    """
    Log a position status update
    
    Args:
        symbol: Stock symbol
        entry_price: Entry price
        current_price: Current price
        pnl_percent: P&L percentage
        status: Position status
    """
    pnl_sign = "+" if pnl_percent >= 0 else ""
    msg = (f"POSITION UPDATE | {symbol} | "
           f"Entry: ₹{entry_price:.2f} | "
           f"Current: ₹{current_price:.2f} | "
           f"P&L: {pnl_sign}{pnl_percent:.2f}% | "
           f"Status: {status}")
    trading_logger.info(msg)


def log_error(error_type, message, exception=None):
    """
    Log an error with details
    
    Args:
        error_type: Type of error
        message: Error message
        exception: Exception object if available
    """
    msg = f"{error_type} | {message}"
    if exception:
        msg += f" | Exception: {str(exception)}"
    errors_logger.error(msg, exc_info=exception is not None)


def log_emergency_exit(reason, positions_count, total_loss_percent):
    """
    Log an emergency kill switch activation
    
    Args:
        reason: Reason for emergency exit
        positions_count: Number of positions closed
        total_loss_percent: Total loss percentage
    """
    msg = (f"🚨 EMERGENCY EXIT TRIGGERED | "
           f"Reason: {reason} | "
           f"Positions Closed: {positions_count} | "
           f"Total Loss: {total_loss_percent:.2f}%")
    trading_logger.critical(msg)
    errors_logger.critical(msg)
