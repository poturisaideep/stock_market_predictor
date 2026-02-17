
import pandas as pd
from scanner import Scanner
from trader import Trader
import config
from logger_config import trading_logger
import logging

# Suppress logs for cleaner output
trading_logger.setLevel(logging.CRITICAL)

def check_market_health():
    print("\n📊 Checking Market Health & Strategy Constraints...\n")
    
    trader = Trader()
    scanner = Scanner(trader)
    
    # Authenticate
    trader.authenticate()
    
    total = len(scanner.universe)
    above_sma = 0
    oversold = 0
    overbought = 0
    volume_surge = 0
    
    results = []
    
    print(f"{'SYMBOL':<15} {'PRICE':<10} {'SMA(200)':<10} {'RSI':<8} {'VOL(x)':<8} {'STATUS'}")
    print("-" * 75)
    
    for i, symbol in enumerate(scanner.universe):
        try:
            df = scanner.fetch_stock_data(symbol)
            if df is None or df.empty or len(df) < config.SMA_PERIOD:
                continue
                
            df = scanner.calculate_indicators(df)
            latest = df.iloc[-1]
            
            price = latest['Close']
            sma = latest['SMA_200']
            rsi = latest['RSI']
            vol_ratio = latest['Volume_Ratio']
            
            # Check conditions
            is_above_sma = price > sma
            is_oversold = rsi < config.RSI_OVERSOLD
            is_overbought = rsi > config.RSI_OVERBOUGHT
            is_vol_high = vol_ratio > config.VOLUME_MULTIPLIER
            
            if is_above_sma: above_sma += 1
            if is_oversold: oversold += 1
            if is_overbought: overbought += 1
            if is_vol_high: volume_surge += 1
            
            status = []
            if not is_above_sma: status.append("Downtrend")
            if is_overbought: status.append("Overbought")
            if is_oversold: status.append("Oversold")
            if is_vol_high: status.append("VolSurge")
            
            status_str = ", ".join(status) if status else "Neutral"
            
            # Highlight interesting ones
            color = ""
            if is_above_sma and is_oversold: color = "👀"  # Watchlist match (ignoring volume)
            
            print(f"{symbol:<15} {price:<10.2f} {sma:<10.2f} {rsi:<8.2f} {vol_ratio:<8.2f} {status_str} {color}")
            
        except Exception as e:
            pass
            # print(f"Error {symbol}: {e}")

    print("-" * 75)
    print(f"\n📉 Market Breadth Summary ({total} Stocks):")
    print(f"   • Uptrend (>200 SMA):  {above_sma} ({above_sma/total:.1%})")
    print(f"   • Downtrend (<200 SMA): {total-above_sma} ({(total-above_sma)/total:.1%})")
    print(f"   • Oversold (RSI<{config.RSI_OVERSOLD}):   {oversold}")
    print(f"   • Overbought (RSI>{config.RSI_OVERBOUGHT}): {overbought}")
    print("\n💡 CONCLUSION:")
    
    if above_sma < total / 2:
        print("   The market is predominantly in a DOWNTREND.")
        print("   Your strategy requires an UPTREND (Price > SMA200), so most stocks are rejected immediately.")
    elif oversold == 0:
        print("   The market is not OVERSOLD enough.")
        print("   Your strategy asks for cheap pullbacks (RSI < 35), but stocks are essentially 'too expensive' right now.")
    else:
        print("   Conditions are mixed. Waiting for perfect alignment of Trend + Pullback + Volume.")

    print("\n✅ Zero signals is NORMAL and SAFE in these conditions.")

if __name__ == "__main__":
    check_market_health()
