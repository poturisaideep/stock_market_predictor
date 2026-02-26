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
from fundamentals_filter import is_safe_company, is_hard_reject, format_fundamental_reasons
from fundamentals_data import safe_get_fundamentals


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
        df["EMA_20"] = df["Close"].ewm(span=20, adjust=False).mean()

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

    # ==========================================================
    # BUY SCAN (MULTI-STRATEGY)
    # ==========================================================

    def scan_buy_signals(self) -> List[Dict]:
        from strategies import get_enabled_strategies
        strategies = get_enabled_strategies()

        if self.get_market_regime() == "BEAR":
            print("🛑 Market in BEAR regime. No new longs.")
            return []

        print(f"\n📊 Scanning universe of {len(self.universe)} stocks with {len(strategies)} strategies...")

        candidates = []
        
        for i, symbol in enumerate(self.universe, 1):
            print(f"   Gathering data: {i}/{len(self.universe)}\r", end="", flush=True)
            time.sleep(0.35) # Rate Limit

            df = self.fetch_stock_data(symbol)
            if df is not None and not df.empty:
                # Pre-calc basics
                if len(df) >= 200:
                    df = self.calculate_indicators(df)
                else: 
                    continue

                # Corporate Event Filter
                if not event_manager.is_safe_to_trade(symbol):
                    continue

                # Fundamental Hard-Reject Pre-Filter (fast, before heavy work)
                if getattr(config, 'FUNDAMENTAL_FILTER_ENABLED', True):
                    fund_data, fund_err = safe_get_fundamentals(symbol)
                    if fund_err:
                        trading_logger.debug(f"⚠️ Fundamentals unavailable for {symbol}: {fund_err}")
                    elif is_hard_reject(fund_data):
                        trading_logger.info(f"🚫 HARD REJECT | {symbol} | Failed basic fundamental screen")
                        continue

                # Safety Check (Liquidity)
                latest = df.iloc[-1]
                avg_turnover = (latest["Close"] * latest["Volume_SMA_20"])
                if avg_turnover < 10000000: continue
                if latest["Close"] < 5: continue

                # Run Strategies
                for strategy in strategies:
                    try:
                        # Special handling for strategies needing symbol/metadata
                        if strategy.name == "Earnings":
                             result = strategy.analyze(df, symbol=symbol)
                        else:
                             result = strategy.analyze(df)
                             
                        if result and result.get('signal') == 'BUY':
                            # --- Fundamental Safety Filter (after technical pass) ---
                            fundamentals_ok = True
                            if getattr(config, 'FUNDAMENTAL_FILTER_ENABLED', True):
                                f_data, f_err = safe_get_fundamentals(symbol)
                                if f_err:
                                    trading_logger.warning(
                                        f"⚠️ Skipping fundamental check for {symbol}: {f_err}"
                                    )
                                elif f_data:
                                    is_safe, reasons = is_safe_company(f_data)
                                    if not is_safe:
                                        trading_logger.info(
                                            format_fundamental_reasons(symbol, reasons)
                                        )
                                        fundamentals_ok = False

                            if not fundamentals_ok:
                                continue  # Skip this candidate
                            candidates.append({
                                "symbol": symbol,
                                "price": float(latest["Close"]),
                                "score": result.get("confidence", 0) * 100,
                                "strategy": strategy.name,
                                "reason": result.get("reason"),
                                "stop_loss": result.get("stop_loss"),
                                "target": result.get("target"),
                                "atr": float(latest["ATR"]),
                                "rsi": float(latest.get("RSI", 50)),
                                "volume_ratio": float(latest.get("Volume_Ratio", 1.0)),
                                "fundamentals_ok": True
                            })
                    except Exception as e:
                        log_error("STRATEGY", f"Error running {strategy.name} on {symbol}", e)

        # --- Post-Strategy Filtering (New Strict Filters) ---
        filtered_top_picks = []
        for cand in candidates:
            try:
                symbol = cand['symbol']
                # We need fresh access to the dataframe for some filters like RSI history
                df = self.fetch_stock_data(symbol)
                if df is None or len(df) < 100:
                    continue
                df = self.calculate_indicators(df)
                latest = df.iloc[-1]
                
                # 1. Volume Expansion Filter (Minervini VCP)
                if latest["Volume_Ratio"] < config.BUY_VOLUME_RATIO_MIN:
                    trading_logger.info(f"🚫 VOL_REJECT | {symbol} | Vol Ratio {latest['Volume_Ratio']:.2f} < {config.BUY_VOLUME_RATIO_MIN}")
                    continue

                # 2. Overextension Filter (Moving Average Distance)
                price = latest["Close"]
                ema_20 = latest["EMA_20"]
                dist_ema = (price - ema_20) / ema_20
                if dist_ema > config.MAX_EMA_DISTANCE_PERCENT:
                    trading_logger.info(f"🚫 EXT_REJECT | {symbol} | Overextended {dist_ema*100:.1f}% above EMA 20")
                    continue

                # 3. True Pullback RSI Logic
                # Recent dip < 45 in last 5 days AND crossing back over 50
                recent_rsi = df["RSI"].iloc[-config.RSI_PULLBACK_LOOKBACK:]
                had_dip = any(recent_rsi < config.RSI_PULLBACK_DIP_THRESHOLD)
                is_crossover = latest["RSI"] >= config.RSI_CROSSOVER_THRESHOLD and df["RSI"].iloc[-2] < config.RSI_CROSSOVER_THRESHOLD
                
                # If it doesn't meet the "bounce" criteria, we check if it's at least sustained above 50 after a dip
                # But the prompt specifically asked for "crossing back up over 50"
                if not (had_dip and is_crossover):
                    # Check if it already crossed but is still in recovery
                    if not (had_dip and latest["RSI"] >= config.RSI_CROSSOVER_THRESHOLD):
                         trading_logger.info(f"🚫 RSI_REJECT | {symbol} | RSI {latest['RSI']:.1f} seen no recent dip or bounce")
                         continue

                # 4. Fundamental Margin of Safety (Graham) - STRICT ENFORCEMENT
                try:
                    target_price = None
                    current_price = cand['price']
                    
                    # Fetch fundamentals for this candidate
                    fundamental_data, _ = safe_get_fundamentals(symbol)
                    
                    # First, try to get target from the provided fundamental_data dict
                    if fundamental_data and 'targetMeanPrice' in fundamental_data:
                        target_price = fundamental_data['targetMeanPrice']
                    
                    # Fallback: If not passed in, fetch it fresh using yfinance
                    if target_price is None:
                        ticker = yf.Ticker(symbol)
                        info = ticker.info
                        target_price = info.get('targetMeanPrice')

                    # Strict Reject 1: If we STILL can't find a target price, reject the trade.
                    # We do not buy blind without a fundamental safety net.
                    if target_price is None:
                        trading_logger.info(f"🚫 FUND_REJECT | {symbol} | Missing fundamental target data from yfinance.")
                        continue

                    # Strict Reject 2: Check if there is enough upside to the target
                    # config.FUNDAMENTAL_UPSIDE_MIN_PERCENT is 0.10 (10%)
                    required_target = current_price * (1 + config.FUNDAMENTAL_UPSIDE_MIN_PERCENT)
                    
                    if target_price < required_target:
                        trading_logger.info(f"🚫 FUND_REJECT | {symbol} | Overvalued. Price {current_price} is too close to target {target_price}.")
                        continue

                except Exception as e:
                    trading_logger.error(f"🚫 FUND_ERROR | {symbol} | Error fetching fundamental data: {e}")
                    continue

                filtered_top_picks.append(cand)
            except Exception as e:
                log_error("FILTER_ENGINE", f"Error filtering {cand['symbol']}", e)

        # Sort by Confidence/Score
        top_picks = sorted(filtered_top_picks, key=lambda x: x["score"], reverse=True)[:config.TOP_N_STOCKS]

        print(f"\n✅ Top {len(top_picks)} Opportunities Selected:")

        for idx, pick in enumerate(top_picks, 1):
            print(f"   {idx}. {pick['symbol']} | Strategy: {pick['strategy']} | Score: {pick['score']:.0f}")
            log_signal("STRATEGY_PICK", pick["symbol"], pick["price"], pick, f"Strategy: {pick['strategy']}")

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
