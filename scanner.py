"""
Scanner Module - Professional Ranking + Quality Pullback Strategy
"""

import pandas as pd
from datetime import datetime, timedelta
import time
import warnings
warnings.simplefilter(action='ignore', category=FutureWarning)

from typing import List, Dict, Optional, Tuple
import numpy as np
from scipy.stats import percentileofscore
import yfinance as yf
import config
from utils import fetch_nifty_symbols
from logger_config import log_signal, log_error, trading_logger
from corporate_events import event_manager
from database import db
from enhanced_stops import ExitEngine
from mtf_analysis import MTFAnalyzer


class RankingEngine:

    def __init__(self, trader):
        self.trader = trader
        
        # Load Universe
        if getattr(config, 'USE_DYNAMIC_UNIVERSE', False):
            print(f"📥 Loading dynamic universe: {config.PREFERRED_INDEX}...")
            self.universe = fetch_nifty_symbols(config.PREFERRED_INDEX)
            
            # Fallback if fetch fails
            if not self.universe:
                print("⚠️ Dynamic fetch failed. Falling back to static list.")
                self.universe = config.NIFTY_BROAD_SYMBOLS
        else:
            self.universe = config.NIFTY_BROAD_SYMBOLS
            
        print(f"✅ Universe loaded: {len(self.universe)} stocks readiness for scan.")


    # ==========================================================
    # DATA FETCH (Angel One)
    # ==========================================================

    def fetch_stock_data(self, symbol: str) -> Optional[pd.DataFrame]:

        try:
            trading_symbol = symbol.replace('.NS', '')
            token = self.trader._get_symbol_token(trading_symbol)

            if not token:
                return None

            to_date = datetime.now()
            from_date = to_date - timedelta(days=365)

            params = {
                "exchange": config.EXCHANGE,
                "symboltoken": token,
                "interval": "ONE_DAY",
                "fromdate": from_date.strftime("%Y-%m-%d %H:%M"),
                "todate": to_date.strftime("%Y-%m-%d %H:%M")
            }

            response = self.trader.smart_api.getCandleData(params)

            if not response or not response.get("status"):
                return None

            data = response.get("data")
            if not data:
                return None

            df = pd.DataFrame(
                data,
                columns=["Date", "Open", "High", "Low", "Close", "Volume"]
            )

            df["Date"] = pd.to_datetime(df["Date"])
            df.set_index("Date", inplace=True)

            for col in ["Open", "High", "Low", "Close", "Volume"]:
                df[col] = pd.to_numeric(df[col])

            return df

        except Exception as e:
            log_error("DATA_FETCH", f"Error fetching {symbol}", e)
            return None


    # ==========================================================
    # MARKET REGIME FILTER
    # ==========================================================

    def get_market_regime(self) -> str:
        try:
            idx = yf.Ticker(config.MARKET_INDEX_SYMBOL)
            hist = idx.history(period="1y")

            if hist.empty:
                return "BULL"

            sma = hist["Close"].rolling(config.REGIME_SMA_PERIOD).mean().iloc[-1]

            if hist["Close"].iloc[-1] > sma:
                return "BULL"
            else:
                return "BEAR"
        except:
            return "BULL"

    # ==========================================================
    # REAL-TIME PRICE FALLBACK (3-TIER)
    # ==========================================================

    def get_latest_price(self, symbol: str, ws_manager=None) -> Optional[float]:
        """
        Institutional 3-Tier Fallback Provider:
        1. WebSocket (Real-time Cache)
        2. HTTP API (Direct Quote)
        3. yfinance (Tertiary Backup)
        """
        # Tier 1: WebSocket
        if ws_manager:
            ws_price = ws_manager.get_price(symbol)
            if ws_price:
                return ws_price

        # Tier 2: Angel One HTTP API
        try:
            quote = self.trader.get_live_quote(symbol)
            if quote and 'ltp' in quote:
                return float(quote['ltp'])
        except Exception as e:
            log_error("TIER2_PRICE", f"HTTP fallback failed for {symbol}", e)

        # Tier 3: yfinance (Last resort, likely delayed)
        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(period="1d")
            if not df.empty:
                trading_logger.warning(f"⚠️ Using delayed yfinance data for {symbol} (Tier 3)")
                return float(df['Close'].iloc[-1])
        except Exception as e:
            log_error("TIER3_PRICE", f"yfinance fallback failed for {symbol}", e)

        return None


    # ==========================================================
    # INDICATORS
    # ==========================================================

    def calculate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:

        df = df.sort_index()

        df["SMA_200"] = df["Close"].rolling(200).mean()
        df["SMA_50"] = df["Close"].rolling(50).mean()

        df["Ret_3M"] = df["Close"].pct_change(63)

        # RSI
        delta = df["Close"].diff()
        gain = delta.clip(lower=0).rolling(14).mean()
        loss = (-delta.clip(upper=0)).rolling(14).mean()
        rs = gain / loss
        df["RSI"] = 100 - (100 / (1 + rs))
        df["RSI"] = df["RSI"].fillna(50)

        # ATR
        high_low = df["High"] - df["Low"]
        high_close = (df["High"] - df["Close"].shift()).abs()
        low_close = (df["Low"] - df["Close"].shift()).abs()

        tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        df["ATR"] = tr.rolling(14).mean()

        df["Vol_Quality"] = df["ATR"] / df["Close"]

        # Volume
        df["Volume_SMA_20"] = df["Volume"].rolling(20).mean()
        df["Volume_Ratio"] = df["Volume"] / df["Volume_SMA_20"]

        return df


    # ==========================================================
    # COMPOSITE SCORING
    # ==========================================================

    def calculate_composite_score(self, symbol: str, df: pd.DataFrame, universe_returns: List[float]) -> Tuple[float, Dict[str, float]]:
        """
        Multi-Timeframe Composite Scoring Engine.
        Combines Weekly, Daily, and 4-Hour analysis.
        """
        if not getattr(config, 'MTF_ENABLED', False):
            # Legacy logic fallback (optional, but requested new MTF as primary)
            return self._legacy_scoring(df, universe_returns), {}
            
        return MTFAnalyzer.get_composite_score(symbol, df)

    def _legacy_scoring(self, df: pd.DataFrame, universe_returns: List[float]) -> float:
        """Original daily-only scoring logic"""
        latest = df.iloc[-1]
        dist_200 = (latest["Close"] - latest["SMA_200"]) / latest["SMA_200"]
        trend_score = 100 if dist_200 > 0.1 else 70 if dist_200 > 0 else 30
        momentum_score = percentileofscore(universe_returns, latest["Ret_3M"]) if universe_returns else 50
        
        rsi = latest["RSI"]
        if 50 <= rsi <= 70: rsi_score = 100
        elif 40 <= rsi < 50 or 70 < rsi <= 85: rsi_score = 60
        else: rsi_score = 20

        vol_ratio = latest["Volume_Ratio"]
        vol_score = 100 if vol_ratio >= 2.0 else 80 if vol_ratio >= 1.2 else 40
        vol_qual = latest["Vol_Quality"]
        vol_qual_score = 100 if vol_qual < 0.02 else 70 if vol_qual < 0.04 else 40

        return (trend_score * config.WEIGHT_TREND +
                momentum_score * config.WEIGHT_MOMENTUM +
                rsi_score * config.WEIGHT_RSI +
                vol_score * config.WEIGHT_VOLUME +
                vol_qual_score * config.WEIGHT_VOLATILITY)


    # ==========================================================
    # BUY SCAN (RANKING SYSTEM)
    # ==========================================================

    def scan_buy_signals(self) -> List[Dict]:

        if self.get_market_regime() == "BEAR":
            print("🛑 Market in BEAR regime. No new longs.")
            return []

        print(f"\n📊 Ranking universe of {len(self.universe)} stocks...")

        raw_data = {}
        metadata = {} # symbol -> {sector, beta}
        universe_returns = []

        for i, symbol in enumerate(self.universe, 1):
            print(f"   Gathering data: {i}/{len(self.universe)}\r", end="", flush=True)
            time.sleep(0.35)

            df = self.fetch_stock_data(symbol)
            if df is not None and len(df) >= 200:
                df = self.calculate_indicators(df)
                raw_data[symbol] = df
                universe_returns.append(df.iloc[-1]["Ret_3M"])
                
                # Fetch Factor Metadata (Sector/Beta)
                try:
                    ticker = yf.Ticker(symbol)
                    info = ticker.info
                    metadata[symbol] = {
                        "sector": info.get("sector", "Unknown"),
                        "beta": info.get("beta", 1.0)
                    }
                except:
                    metadata[symbol] = {"sector": "Unknown", "beta": 1.0}

        scored_stocks = []

        for symbol, df in raw_data.items():

            score, breakdown = self.calculate_composite_score(symbol, df, universe_returns)

            if score < config.MTF_MIN_SCORE:
                continue

            # Corporate Event Filter (New)
            if not event_manager.is_safe_to_trade(symbol):
                continue

            latest = df.iloc[-1]

            # Binary filters removed in favor of weighted ranking.
            # Only essential "Safety" filter remains (liquidity/extreme vol)
            if latest["SMA_200"] <= 0 or latest["Close"] < 5: # No penny stocks under 5 INR
                continue
                
            # Liquidity Factor: Average Daily Volume for Risk Manager
            avg_vol = df["Volume"].rolling(20).mean().iloc[-1]
            avg_turnover = (df["Close"] * df["Volume"]).rolling(20).mean().iloc[-1]
            
            if avg_turnover < 10000000: # < 1 Crore turnover
                continue

            scored_stocks.append({
                "symbol": symbol,
                "score": float(score),
                "mtf_breakdown": breakdown,
                "price": float(latest["Close"]),
                "atr": float(latest["ATR"]),
                "rsi": float(latest["RSI"]),
                "volume_ratio": float(latest["Volume_Ratio"]),
                "sma_200": float(latest["SMA_200"]),
                "avg_volume": float(avg_vol),
                "event_free": True,
                "sector": metadata.get(symbol, {}).get("sector", "Unknown"),
                "beta": metadata.get(symbol, {}).get("beta", 1.0)
            })

        top_picks = sorted(scored_stocks, key=lambda x: x["score"], reverse=True)[:config.TOP_N_STOCKS]

        print(f"\n✅ Top {len(top_picks)} Opportunities Selected:")

        for idx, pick in enumerate(top_picks, 1):
            print(f"   {idx}. {pick['symbol']} (Score: {pick['score']:.1f}) @ ₹{pick['price']:.2f}")
            log_signal("RANK_PICK", pick["symbol"], pick["price"], pick, "Top Ranked Stock")

        return top_picks


    # ==========================================================
    # SELL SCAN (ADVANCED EXIT SYSTEM)
    # ==========================================================

    def scan_sell_signals(self, positions: List[Dict]) -> List[Dict]:
        """
        Scan active positions for multi-level exit triggers.
        Utilizes Volatility, Support, Time-Decay, and Momentum Stops.
        """
        sell_signals = []
        for pos in positions:
            symbol = pos['symbol']
            current_price = pos['current_price']
            
            # Fetch recent history for advanced stop calculation (Support/Momentum)
            df = self.fetch_stock_data(symbol)
            if df is None or len(df) < 20:
                continue
            
            # Calculate indicators (RSI, ATR etc.)
            df = self.calculate_indicators(df)
            
            # Calculate institutional level stop
            optimal_stop, active_type = ExitEngine.calculate_optimal_stop(pos, df)
            
            # Update position peak in database (ensure peak is updated)
            if current_price > pos.get('peak_price', 0.0):
                pos['peak_price'] = current_price
                db.upsert_position(pos)

            # Check if current price hit the optimal (tightest) stop
            if current_price < optimal_stop:
                trading_logger.info(f"🛑 EXIT_TRIGGER | {symbol} hit {active_type} at ₹{optimal_stop:.2f}")
                sell_signals.append({
                    "symbol": symbol,
                    "quantity": pos['quantity'],
                    "price": current_price,
                    "reason": f"{active_type} Triggered",
                    "pnl": (current_price - pos['entry_price']) / pos['entry_price'] * 100 if pos.get('entry_price') else 0.0
                })
        
        # Add Corporate Event Exits
        for pos in positions:
            if event_manager.needs_event_exit(pos['symbol']):
                event_date = event_manager.fetch_event_date(pos['symbol'])
                trading_logger.info(f"🚨 EVENT_EXIT | Closing {pos['symbol']} due to event on {event_date}")
                sell_signals.append({
                    "symbol": pos['symbol'],
                    "quantity": pos['quantity'],
                    "price": pos['current_price'],
                    "reason": f"Corporate Event Exit ({event_date})",
                    "pnl": (pos['current_price'] - pos['entry_price']) / pos['entry_price'] * 100 if pos.get('entry_price') else 0.0
                })

        return sell_signals
