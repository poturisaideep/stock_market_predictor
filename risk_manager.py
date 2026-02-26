"""
Risk Manager Module - Professional Position Sizing and Risk Control
Implements portfolio-level risk rules and cost modeling
"""

from typing import Dict, List, Optional, Tuple
import config
import math
import pandas as pd
import numpy as np
import yfinance as yf
from datetime import datetime, timedelta


# ==========================================================
# COST MODEL (INDIAN DELIVERY BROKERAGE + TAXES)
# ==========================================================

def calculate_indian_costs(
    qty: int,
    price: float,
    side: str = "BUY",
    slippage_rate: float = 0.001
) -> Tuple[float, float]:
    """
    Realistic Indian Brokerage & Tax Model (Delivery)
    Returns: (total_fees, slippage)
    """

    total_value = qty * price

    brokerage = 20.0  # per leg
    stt = total_value * 0.001  # 0.1%
    exchange_charges = total_value * 0.0000325
    gst = (brokerage + exchange_charges) * 0.18
    sebi_charges = total_value * 0.000001
    stamp_duty = (total_value * 0.00015) if side == "BUY" else 0
    slippage = total_value * slippage_rate

    total_fees = brokerage + stt + exchange_charges + gst + sebi_charges + stamp_duty

    return total_fees, slippage


# ==========================================================
# ATR-BASED POSITION SIZING
# ==========================================================

def calculate_position_size_atr(
    total_capital: float,
    price: float,
    atr: float
) -> Tuple[int, float]:
    """
    Risk per trade based on ATR stop distance.
    """

    if price <= 0 or atr <= 0:
        return 0, 0.0

    risk_amount = total_capital * config.RISK_PER_TRADE_PERCENT
    stop_distance = atr * config.STOP_LOSS_ATR_MULT

    if stop_distance <= 0:
        return 0, 0.0

    quantity = math.floor(risk_amount / stop_distance)

    # Cap max capital per trade
    max_investment = total_capital * config.MAX_POSITION_CAP_PERCENT

    if quantity * price > max_investment:
        quantity = math.floor(max_investment / price)

    investment = quantity * price

    return quantity, investment


# ==========================================================
# DAILY LOSS KILL SWITCH
# ==========================================================

def check_daily_loss(current_day_pnl: float, total_capital: float) -> bool:
    """
    Stop trading if daily loss exceeds configured % of capital.
    """
    max_loss_allowed = total_capital * config.MAX_DAILY_LOSS_PERCENT

    if current_day_pnl <= -max_loss_allowed:
        print(f"⚠ DAILY LOSS LIMIT HIT: ₹{current_day_pnl:.2f}")
        print("Trading halted for the day.")
        return True

    return False


# ==========================================================
# ADVANCED RISK GUARDS (SECTOR, VOLATILITY, CORRELATION)
# ==========================================================

def get_sector_exposure(open_positions: List[Dict]) -> Dict[str, float]:
    """Calculate current exposure percentage per sector."""
    total_value = sum(pos['quantity'] * pos.get('current_price', pos.get('entry_price', 0)) for pos in open_positions)
    if total_value == 0:
        return {}
        
    sector_map = {}
    for pos in open_positions:
        sector = pos.get('sector', 'Unknown')
        value = pos['quantity'] * pos.get('current_price', pos.get('entry_price', 0))
        sector_map[sector] = sector_map.get(sector, 0) + (value / total_value)
        
    return sector_map

def calculate_correlation(symbol1: str, symbol2: str, days: int = 30) -> float:
    """Calculate rolling Pearson correlation between two stocks."""
    try:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days + 10) # Buffer for non-trading days
        
        data = yf.download([symbol1, symbol2], start=start_date, end=end_date, progress=False)['Close']
        if data.empty or len(data) < 15:
            return 0.0
            
        corr = data.pct_change().corr().iloc[0, 1]
        return float(corr) if not np.isnan(corr) else 0.0
    except:
        return 0.0

def calculate_vol_adjustment(price: float, atr: float, beta: float) -> float:
    """
    Scale multiplier: 1.0 (Normal) down to 0.4 (High Risk)
    """
    # 1. Volatility Scaling (ATR/Price)
    vol_ratio = atr / price
    # Typical swing is 2-4%. If 8%, we reduce size.
    vol_scale = 1.0 - (min(vol_ratio, config.MAX_ATR_PERCENT) / config.MAX_ATR_PERCENT) * config.VOLATILITY_SCALING_FACTOR
    
    # 2. Beta Scaling
    # Beta > 1.5 is high risk.
    beta_scale = 1.0
    if beta > 1.5:
        beta_scale = 1.0 - (min(beta - 1.5, 2.0) / 2.0) * 0.3 # Max 30% reduction for high beta
        
    return max(0.4, vol_scale * beta_scale)


def validate_portfolio_risk(
    signal: Dict,
    portfolio_value: float,
    open_positions: List[Dict]
) -> Tuple[bool, float, List[str]]:
    """
    Institutional Risk Hub.
    Returns: (is_valid, adjusted_quantity, rejection_reasons)
    """
    reasons = []
    symbol = signal["symbol"]
    price = signal["price"]
    atr = signal["atr"]
    beta = signal.get("beta", 1.0)
    sector = signal.get("sector", "Unknown")
    
    # --- 1. Basic Sizing ---
    base_qty, investment = calculate_position_size_atr(portfolio_value, price, atr)
    
    # --- 2. Volatility & Beta Scaling ---
    scale_factor = calculate_vol_adjustment(price, atr, beta)
    adjusted_qty = math.floor(base_qty * scale_factor)
    
    if adjusted_qty <= 0:
        return False, 0, ["Risk-adjusted quantity is zero"]

    # --- 3. Sector Exposure ---
    sector_exposures = get_sector_exposure(open_positions)
    current_sector_pct = sector_exposures.get(sector, 0.0)
    potential_sector_pct = (adjusted_qty * price) / portfolio_value
    
    if (current_sector_pct + potential_sector_pct) > config.MAX_SECTOR_EXPOSURE:
        reasons.append(f"Sector Cap Exceeded: {sector} would reach { (current_sector_pct + potential_sector_pct)*100:.1f}%")

    # --- 4. Correlation Guard ---
    high_corr_exposure = 0.0
    for pos in open_positions:
        corr = calculate_correlation(symbol, pos['symbol'])
        if corr > config.MAX_CORRELATION_THRESHOLD:
            reasons.append(f"High Correlation: {corr:.2f} with {pos['symbol']}")
        
        if corr > 0.5:
            high_corr_exposure += (pos['quantity'] * pos.get('current_price', pos.get('entry_price', 0))) / portfolio_value

    if (high_corr_exposure + potential_sector_pct) > config.MAX_CORRELATED_EXPOSURE:
         reasons.append(f"Correlated Hub Cap: Total exposure to correlated cluster would hit {(high_corr_exposure + potential_sector_pct)*100:.1f}%")

    # Final Decision
    is_valid = len(reasons) == 0
    return is_valid, adjusted_qty, reasons


# ==========================================================
# TRADE VALIDATION ENGINE
# ==========================================================

def validate_trade(
    signal: Dict,
    portfolio_value: float,
    current_positions: int,
    open_positions: List[Dict]
) -> Tuple[bool, Optional[Dict], str]:

    symbol = signal["symbol"]
    price = signal["price"]
    atr = signal["atr"]

    # 0️⃣ Fundamental Margin of Safety (Graham) - STRICT ENFORCEMENT
    try:
        target_price = None
        
        # Fetch target using yfinance
        ticker = yf.Ticker(symbol)
        info = ticker.info
        target_price = info.get('targetMeanPrice')

        # Strict Reject 1: Missing target price
        if target_price is None:
            return False, None, f"Fundamental Rejected: Missing analyst target price for {symbol}"

        # Strict Reject 2: Not enough upside
        required_target = price * (1 + config.FUNDAMENTAL_UPSIDE_MIN_PERCENT)
        
        if target_price < required_target:
            return False, None, f"Fundamental Rejected: Overvalued. Price {price} is too close to target {target_price}"

    except Exception as e:
        return False, None, f"Fundamental Rejected: Error fetching data for {symbol}: {e}"

    # 1️⃣ Concurrent trades limit
    if current_positions >= config.MAX_CONCURRENT_TRADES:
        return False, None, "Max concurrent trades reached"

    # 2️⃣ Volatility Filter (avoid junk stocks)
    if atr / price > config.MAX_ATR_PERCENT:
        return False, None, "ATR too high (excess volatility)"

    # 3️⃣ Advanced Portfolio Risk (Sector, Correlation, Volatility Scaling)
    is_risk_valid, adjusted_qty, risk_reasons = validate_portfolio_risk(
        signal, portfolio_value, open_positions
    )
    
    if not is_risk_valid:
        return False, None, f"Risk Rejected: {', '.join(risk_reasons)}"

    # 4️⃣ Position sizing (Legacy fallback/override)
    # We use adjusted_qty from validate_portfolio_risk
    quantity = adjusted_qty
    investment = quantity * price

    # 5️⃣ Liquidity Check
    avg_volume = signal.get("avg_volume", 0)
    if avg_volume > 0:
        # Never take more than 0.5% of daily volume to minimize slippage
        liquidity_limit = avg_volume * 0.005
        if quantity > liquidity_limit:
            quantity = math.floor(liquidity_limit)
            investment = quantity * price
            if quantity <= 0:
                return False, None, "Insufficient liquidity for position"

    # 6️⃣ Exposure cap check (Total Portfolio)
    current_exposure = sum(
        pos["quantity"] * pos.get("current_price", pos.get("entry_price", 0))
        for pos in open_positions
    )
    exposure_limit = portfolio_value * config.MAX_PORTFOLIO_EXPOSURE
    
    if current_exposure + investment > exposure_limit:
        return False, None, "Trade exceeds total portfolio exposure cap"

    # 7️⃣ ATR-based exits
    stop_loss = price - (atr * config.STOP_LOSS_ATR_MULT)
    take_profit = price + (atr * config.TAKE_PROFIT_ATR_MULT)

    # 6️⃣ Expected Value Filter
    buy_fees, buy_slip = calculate_indian_costs(quantity, price, "BUY")
    sell_fees, sell_slip = calculate_indian_costs(quantity, take_profit, "SELL")

    total_costs = buy_fees + buy_slip + sell_fees + sell_slip
    projected_reward = (take_profit - price) * quantity

    if projected_reward < config.EXPECTED_REWARD_MULT * total_costs:
        ratio = projected_reward / total_costs if total_costs > 0 else 0
        return False, None, f"Low EV: Reward {ratio:.1f}x costs"

    trade_details = {
        "symbol": symbol,
        "price": price,
        "quantity": quantity,
        "investment": investment,
        "stop_loss": stop_loss,
        "take_profit": take_profit,
        "atr": atr,
        "score": signal.get("score", 0),
        "sector": signal.get("sector", "Unknown"),
        "beta": signal.get("beta", 1.0)
    }

    return True, trade_details, "Trade validated"


# ==========================================================
# ALERT FORMATTING
# ==========================================================

def format_trade_alert(trade_details: Dict) -> str:

    border = config.ALERT_BORDER * config.ALERT_WIDTH

    alert = f"\n{border}\n"
    alert += f"{config.ALERT_EMOJI_BUY} TRADE ALERT - SIGNAL\n"
    alert += f"{border}\n\n"

    alert += f"Symbol: {trade_details['symbol']}\n"
    alert += f"Score: {trade_details['score']:.1f}/100\n"
    alert += f"Entry Price: ₹{trade_details['price']:.2f}\n\n"

    alert += "Position Details:\n"
    alert += f"  • Quantity: {trade_details['quantity']}\n"
    alert += f"  • Investment: ₹{trade_details['investment']:,.2f}\n\n"

    alert += "ATR-Based Exits:\n"
    alert += f"  • Stop Loss: ₹{trade_details['stop_loss']:.2f}\n"
    alert += f"  • Take Profit: ₹{trade_details['take_profit']:.2f}\n\n"

    alert += f"{border}\n"

    return alert


def format_sell_alert(sell_signal: Dict) -> str:

    border = config.ALERT_BORDER * config.ALERT_WIDTH

    alert = f"\n{border}\n"
    alert += f"{config.ALERT_EMOJI_SELL} SELL SIGNAL\n"
    alert += f"{border}\n\n"

    alert += f"Symbol: {sell_signal['symbol']}\n"
    alert += f"Reason: {sell_signal['reason']}\n\n"

    alert += f"Entry Price: ₹{sell_signal['entry_price']:.2f}\n"
    alert += f"Current Price: ₹{sell_signal['price']:.2f}\n"
    alert += f"Quantity: {sell_signal['quantity']}\n\n"

    pnl_percent = sell_signal['pnl_percent']
    pnl_amount = (sell_signal['price'] - sell_signal['entry_price']) * sell_signal['quantity']

    alert += f"P&L: {pnl_percent:+.2f}% (₹{pnl_amount:+,.2f})\n\n"
    alert += f"{border}\n"

    return alert
