"""
Main Trading Bot - Automated Swing Trading System
Orchestrates scanning, analysis, and trading execution
"""

import os
import sys
import argparse
import time as _time
import json
import math
from datetime import datetime, time as datetime_time
from dotenv import load_dotenv

import config
from corporate_events import event_manager
from scanner import RankingEngine
from trader import Trader
from risk_manager import (
    validate_trade, format_trade_alert, format_sell_alert,
    check_daily_loss
)
from utils import (
    is_market_hours, get_market_status, get_user_confirmation,
    print_banner, print_portfolio_summary, print_signal_summary
)
from database import db
from websocket_manager import WebSocketManager
from monitoring import MonitoringManager, PerformanceMetrics
from circuit_breakers import BreakerManager
from adaptive_params import AdaptiveEngine
from paper_trading import PaperTrader
from logger_config import (
    trading_logger, log_emergency_exit, log_error
)


class TradingBot:
    """
    Main trading bot orchestrator
    """
    
    def __init__(self, paper_mode: bool = False):
        """Initialize the trading bot"""
        load_dotenv()
        
        self.paper_mode = paper_mode
        self.trader = PaperTrader() if paper_mode else Trader()
        
        # Scanner now requires trader instance for data fetching
        self.scanner = RankingEngine(self.trader)
        self.ws_manager = WebSocketManager(self.trader)
        self.monitor = MonitoringManager(self.trader)
        self.breakers = BreakerManager(self.trader)
        
        self.starting_balance = None
        self.initial_capital = float(os.getenv('INITIAL_CAPITAL', 10000))
        
        print_banner("Automated Swing Trading Bot v1.0")
        print(f"Strategy: Quality Pullback (Minervini + Graham)")
        print(f"Universe: Nifty Midcap 100")
        print(f"Capital: ₹{self.initial_capital:,.2f}\n")

        # Migrate legacy JSON data if it exists
        db.migrate_json_data("cache/positions_metadata.json")
        
        if self.paper_mode:
            self.active_positions = {p['symbol']: p for p in db.get_paper_positions()}
        else:
            self.active_positions = {p['symbol']: p for p in db.get_active_positions()}
    
    def initialize(self) -> bool:
        """
        Initialize and authenticate with broker
        
        Returns:
            True if initialization successful
        """
        print("🔐 Authenticating with Angel One...")
        
        if not self.trader.authenticate():
            print("❌ Authentication failed! Check your credentials in .env file")
            return False
        
        print("✅ Authentication successful!\n")

        # Maintenance Check (Adaptation)
        if getattr(config, 'ADAPTIVE_PARAMS_ENABLED', False):
            self.review_adaptive_parameters()
        
        # Start WebSocket after successful auth
        self.ws_manager.start()
        
        # Initial health check
        self.monitor.check_health()
        
        # Initial subscription for existing positions
        active_symbols = list(self.active_positions.keys())
        if active_symbols:
            self.ws_manager.add_symbols(active_symbols)
        
        # Get current portfolio value
        portfolio_value = self.trader.get_portfolio_value()
        self.starting_balance = portfolio_value if portfolio_value > 0 else self.initial_capital
        
        return True
    
    def check_market_hours(self) -> bool:
        """
        Check if market is open
        
        Returns:
            True if market is open
        """
        status = get_market_status()
        print(f"📅 Market Status: {status}\n")
        
        return is_market_hours()
    
    def check_emergency_exit(self) -> bool:
        """
        Check if emergency kill switch should be triggered
        
        Returns:
            True if emergency exit executed
        """
        current_balance = self.trader.get_portfolio_value()
        
        if current_balance <= 0:
            return False
        
        pnl = current_balance - self.starting_balance
        is_emergency = check_daily_loss(pnl, self.starting_balance)
        
        if is_emergency:
            print("\n" + "!" * 60)
            print("🚨 EMERGENCY KILL SWITCH ACTIVATED 🚨")
            
            try:
                print("🔻 Closing ALL positions immediately...")
                self.trader.close_all_positions()
                print("✅ All positions closed. Bot stopping.")
            except Exception as e:
                trading_logger.critical(f"Failed to execute emergency exit: {e}")
            
            return True

        return False
            

    
    def scan_for_opportunities(self):
        """
        Scan market for buy signals
        
        Returns:
            List of buy signals
        """
        print_banner("SCANNING FOR OPPORTUNITIES")
        signals = self.scanner.scan_buy_signals()
        return signals
    
    def monitor_positions(self, positions=None):
        """
        Monitor open positions for exit signals with SQLite tracking
        """
        if positions is None:
            _time.sleep(1)
            positions = self.trader.get_positions()
        
        if not positions:
            # Health & Heartbeat
            self.monitor.check_health()
            self.monitor.heartbeat()

            # 6. Sleep until next cycle
            # Clear internal cache but keep DB records (marked inactive if closed)
            self.active_positions = {}
            print("📊 No open positions to monitor\n")
            return []
        
        # Sync DB with current broker positions
        if self.paper_mode:
            db_positions = {p['symbol']: p for p in db.get_paper_positions()}
        else:
            db_positions = {p['symbol']: p for p in db.get_active_positions()}
        
        # Perform reconciliation
        self.monitor.reconcile_positions(positions)
        
        updated_positions = []
        for pos in positions:
            symbol = pos['symbol']
            
            # Tier 1-3 Fallback Price Logic
            current_price = self.scanner.get_latest_price(symbol, self.ws_manager)
            if current_price:
                pos['current_price'] = current_price
            else:
                current_price = pos['current_price'] # Keep existing if all tiers fail
            
            # Get existing metadata or create new
            if symbol not in db_positions:
                pos_meta = {
                    "symbol": symbol,
                    "entry_price": pos.get('entry_price', 0.0),
                    "entry_date": datetime.now().strftime("%Y-%m-%d"),
                    "quantity": pos['quantity'],
                    "peak_price": current_price,
                    "current_atr": pos.get('atr', 0.0),
                    "stop_loss": pos.get('stop_loss', 0.0)
                }
            else:
                pos_meta = db_positions[symbol]
                # Update peak if new high reached
                if current_price > pos_meta["peak_price"]:
                    pos_meta["peak_price"] = current_price
            
            # Save to DB
            if self.paper_mode:
                db.set_paper_position(pos_meta)
            else:
                db.upsert_position(pos_meta)
            
            # Attach peak to position dict for scanner
            pos['peak'] = pos_meta["peak_price"]
            updated_positions.append(pos)
            self.active_positions[symbol] = pos_meta
        
        # Check for closed positions (in DB but not in broker)
        broker_symbols = {p['symbol'] for p in positions}
        for symbol in db_positions:
            if symbol not in broker_symbols:
                if self.paper_mode:
                    db.remove_paper_position(symbol)
                else:
                    db.deactivate_position(symbol)
                
                if symbol in self.active_positions:
                    del self.active_positions[symbol]

        sell_signals = self.scanner.scan_sell_signals(updated_positions)
        return sell_signals
    
    def execute_buy(self, signal: dict, available_cash: float, current_positions: int) -> bool:
        """
        Execute a buy trade after user approval
        """
        # Get total portfolio value for risk-based sizing
        portfolio_value = self.trader.get_portfolio_value()
        if portfolio_value <= 0:
            portfolio_value = self.initial_capital
            
        # Get open positions for exposure check and enrich with metadata
        raw_positions = self.trader.get_positions()
        open_positions = []
        for pos in raw_positions:
            symbol = pos['symbol']
            meta = self.active_positions.get(symbol, {})
            pos['sector'] = meta.get('sector', 'Unknown')
            pos['beta'] = meta.get('beta', 1.0)
            open_positions.append(pos)
            
        # Validate trade with full portfolio context
        is_valid, trade_details, message = validate_trade(
            signal, 
            portfolio_value, 
            current_positions, 
            open_positions
        )
        
        # Apply Breaker Scaling
        _, _, sizing_mult = self.breakers.check_all_breakers(current_positions)
        if sizing_mult < 1.0:
            trade_details['quantity'] = math.floor(trade_details['quantity'] * sizing_mult)
            trade_details['investment'] = trade_details['quantity'] * trade_details['price']
            if trade_details['quantity'] <= 0:
                print("❌ Sizing mult reduced quantity to zero. Skipping.")
                return False
        
        if not is_valid:
            print(f"❌ Trade rejected: {message}\n")
            return False
            
        # --- News Check Integration ---
        clean_symbol = signal['symbol'].replace('.NS', '')
        print(f"\n📰 SYSTEM RECOMMENDATION: Please check latest news for {clean_symbol}!")
        print(f"   Use Screener.in or Google Finance for fundamental verification.\n")
        
        # Show trade alert
        alert = format_trade_alert(trade_details)
        print(alert)
        
        # Get user approval
        if not self.paper_mode: # Always auto-approve in paper mode for simulation? No, let's keep it consistent.
            if not get_user_confirmation("Approve this trade? (y/n): "):
                print("⏭️  Trade skipped by user\n")
                trading_logger.info(f"Trade skipped by user: {signal['symbol']}")
                return False
        else:
            print("🧪 Paper Mode: Auto-approving simulated trade.")
        
        # Execute order
        print("\n📤 Placing order...")
        order_id = self.trader.place_order(
            symbol=trade_details['symbol'],
            quantity=trade_details['quantity'],
            order_type="BUY"
        )
        
        if order_id:
            print(f"✅ Order placed successfully! Order ID: {order_id}\n")
            
            # Log new position to DB
            pos_data = {
                "symbol": trade_details['symbol'],
                "entry_price": trade_details['price'],
                "entry_date": datetime.now().strftime("%Y-%m-%d"),
                "quantity": trade_details['quantity'],
                "peak_price": trade_details['price'],
                "current_atr": trade_details.get('atr', 0.0),
                "stop_loss": trade_details.get('stop_loss', 0.0),
                "sector": trade_details.get('sector', 'Unknown'),
                "beta": trade_details.get('beta', 1.0),
                "current_price": trade_details['price']
            }
            if self.paper_mode:
                db.set_paper_position(pos_data)
            else:
                db.upsert_position(pos_data)
            
            # Add to WebSocket subscriptions
            self.ws_manager.add_symbols([trade_details['symbol']])
            
            # Send Telegram Alert
            self.monitor.send_trade_alert(
                trade_details['symbol'], trade_details['quantity'], trade_details['price'], "BUY"
            )
            
            return True
    
    def execute_sell(self, signal: dict) -> bool:
        """
        Execute a sell trade after user approval
        """
        # Show sell alert
        alert = format_sell_alert(signal)
        print(alert)
        
        # Get user approval
        if not self.paper_mode:
            if not get_user_confirmation("Approve this sell? (y/n): "):
                print("⏭️  Sell skipped by user\n")
                trading_logger.info(f"Sell skipped by user: {signal['symbol']}")
                return False
        else:
            print("🧪 Paper Mode: Auto-approving simulated exit.")
        
        # Execute order
        print("\n📤 Placing sell order...")
        position = {
            'symbol': signal['symbol'],
            'quantity': signal['quantity']
        }
        
        if self.trader.close_position(position) if hasattr(self.trader, 'close_position') else self.trader.place_order(signal['symbol'], signal['quantity'], "SELL"):
            print(f"✅ Sell order placed successfully!\n")
            
            # Fetch position meta for logging
            pos_meta = self.active_positions.get(signal['symbol'], {})
            
            # Log completed trade
            trade_log = {
                "symbol": signal['symbol'],
                "entry_date": pos_meta.get('entry_date', 'Unknown'),
                "entry_price": pos_meta.get('entry_price', 0.0),
                "exit_date": datetime.now().strftime("%Y-%m-%d"),
                "exit_price": signal.get('price', 0.0),
                "quantity": signal['quantity'],
                "pnl": signal.get('pnl', 0.0),
                "reason": signal.get('reason', 'Manual Exit')
            }
            if self.paper_mode:
                db.log_paper_trade(trade_log)
                db.remove_paper_position(signal['symbol'])
            else:
                db.log_trade(trade_log)
                db.deactivate_position(signal['symbol'])
                
            if signal['symbol'] in self.active_positions:
                del self.active_positions[signal['symbol']]
            
            # Send Telegram Alert
            self.monitor.send_trade_alert(
                signal['symbol'], signal['quantity'], signal.get('price', 0.0), "SELL"
            )
                
            return True
    
    def run_scan_mode(self):
        """
        Run in scan-only mode (no trading)
        """
        if not self.check_market_hours():
            print("⚠️  Running scan outside market hours (data may be delayed)\n")
        
        # Scan for opportunities
        buy_signals = self.scan_for_opportunities()
        
        # Safety delay after heavy scan
        print("\n⏳ Fetching portfolio status...")
        _time.sleep(2)
        
        # Get portfolio info once
        funds = self.trader.get_funds()
        positions = self.trader.get_positions()
        
        # Monitor positions using already fetched positions
        sell_signals = self.monitor_positions(positions=positions)
        
        # Display summary
        print_signal_summary(buy_signals, sell_signals)
        
        # Display portfolio summary
        available_funds = float(funds.get('availablecash', 0)) if isinstance(funds, dict) and 'availablecash' in funds else (funds.get('available_funds', 0) if isinstance(funds, dict) else self.initial_capital)
        print_portfolio_summary(available_funds, positions, self.starting_balance)
    
    def run_monitor_mode(self):
        """
        Run in monitor-only mode (check positions only)
        """
        print_banner("MONITORING MODE")
        # 1. Sync & Monitor Positions
        sell_signals = self.monitor_positions() # This returns sell_signals
        
        # Get current positions for breaker check
        positions = self.trader.get_positions()

        # Check Circuit Breakers
        is_allowed, reason, sizing_mult = self.breakers.check_all_breakers(len(positions))
        if not is_allowed:
            print(f"🛑 CIRCUIT BREAKER ACTIVE: {reason}")
            if "EMERGENCY" in reason:
                self.emergency_liquidate_all(positions)
            return
            
        if sizing_mult < 1.0:
            print(f"⚠️ RISK SCALE ACTIVE: New positions will be {sizing_mult*100}% size.")
        
        if sell_signals:
            print(f"\n🔔 Found {len(sell_signals)} exit signal(s)\n")
            for signal in sell_signals:
                self.execute_sell(signal)
        else:
            print("✅ All positions within targets\n")
        
        # Show portfolio
        _time.sleep(1)
        funds = self.trader.get_funds()
        available_funds = float(funds.get('availablecash', 0)) if isinstance(funds, dict) and 'availablecash' in funds else (funds.get('available_funds', 0) if isinstance(funds, dict) else self.initial_capital)
        print_portfolio_summary(available_funds, positions, self.starting_balance)
    
    def run_trading_mode(self):
        """
        Run full trading mode (scan + monitor + execute)
        """
        if not self.check_market_hours():
            print("❌ Trading only allowed during market hours (09:15 - 15:30 IST)")
            print("   Use --scan mode to analyze outside market hours\n")
            return
        
        if self.check_emergency_exit():
            return
        
        funds_dict = self.trader.get_funds()
        if funds_dict is None:
            print("❌ Failed to fetch available funds\n")
            return
        
        available_funds = float(funds_dict.get('availablecash', 0)) if 'availablecash' in funds_dict else float(funds_dict.get('available_funds', 0))
        
        _time.sleep(1)
        positions = self.trader.get_positions()
        current_positions = len(positions)
        
        is_allowed, reason, sizing_mult = self.breakers.check_all_breakers(current_positions)
        if not is_allowed:
            print(f"🛑 CIRCUIT BREAKER ACTIVE: {reason}")
            if "EMERGENCY" in reason:
                self.emergency_liquidate_all(positions)
            return
            
        if sizing_mult < 1.0:
            print(f"⚠️ RISK SCALE ACTIVE: New positions will be {sizing_mult*100}% size.")
        
        print_banner("MONITORING EXISTING POSITIONS")
        sell_signals = self.scanner.scan_sell_signals(positions)
        
        if sell_signals:
            print(f"🔔 Found {len(sell_signals)} exit signal(s)\n")
            for signal in sell_signals:
                if self.execute_sell(signal):
                    current_positions -= 1
                    _time.sleep(1)
                    funds_dict = self.trader.get_funds()
                    if funds_dict:
                        available_funds = float(funds_dict.get('availablecash', 0)) if 'availablecash' in funds_dict else float(funds_dict.get('available_funds', 0))
        
        if current_positions < config.MAX_CONCURRENT_TRADES:
            buy_signals = self.scan_for_opportunities()
            
            if buy_signals:
                print(f"🎯 Found {len(buy_signals)} buy signal(s)\n")
                for signal in buy_signals:
                    if current_positions >= config.MAX_CONCURRENT_TRADES:
                        print(f"⚠️  Position limit reached ({config.MAX_CONCURRENT_TRADES}). Skipping remaining signals.\n")
                        break
                    
                    if self.execute_buy(signal, available_funds, current_positions):
                        current_positions += 1
                        _time.sleep(1)
                        funds_dict = self.trader.get_funds()
                        if funds_dict:
                            available_funds = float(funds_dict.get('availablecash', 0)) if 'availablecash' in funds_dict else float(funds_dict.get('available_funds', 0))
                        
                        if self.check_emergency_exit():
                            return
        
        positions = self.trader.get_positions()
        funds = float(funds_dict.get('availablecash', 0)) if funds_dict and 'availablecash' in funds_dict else (float(funds_dict.get('available_funds', 0)) if funds_dict else self.initial_capital)
        print_portfolio_summary(funds, positions, self.starting_balance)
        self.update_performance_stats()
        
        metrics = PerformanceMetrics.calculate_live_metrics()
        stats = {
            "pnl_pct": metrics.get('sharpe', 0.0),
            "pos_count": len(positions),
            "balance": self.trader.get_portfolio_value(),
            "status": "Session Ended"
        }
        self.monitor.send_summary(stats)
    
    def emergency_liquidate_all(self, positions: List[Dict]):
        """Emergency exit all positions during market crash"""
        print("\n🚨 EMERGENCY LIQUIDATION TRIGGERED! 🚨")
        trading_logger.critical("EMERGENCY_LIQUIDATION | Closing all positions due to market crash.")
        self.monitor.telegram.send_message("🚨 <b>EMERGENCY LIQUIDATION</b>\nMarket crash detected. Closing all positions!", priority='critical')
        
        for pos in positions:
            print(f"📤 Closing {pos['symbol']}...")
            symbol = pos['symbol']
            fake_signal = {
                "symbol": symbol,
                "quantity": pos['quantity'],
                "price": pos.get('current_price', 0.0),
                "reason": "EMERGENCY MARKET CRASH"
            }
            self.execute_sell(fake_signal)
            
        print("✅ Emergency liquidation complete.\n")
    
    def review_adaptive_parameters(self):
        """Weekly review and adjustment of parameters"""
        now = datetime.now()
        if now.weekday() == config.ADAPTATION_REVIEW_DAY:
            last_review = db.get_system_state("last_adaptive_review")
            today_str = now.strftime("%Y-%m-%d")
            
            if last_review != today_str:
                print("🧠 Running Weekly Parameter Adaptation Review...")
                result = AdaptiveEngine.review_and_adjust(self.trader)
                
                if result['status'] == 'applied':
                    changes = result['changes']
                    msg = "🧠 <b>Bot Parameters Adapted</b>\n\n"
                    for c in changes:
                        msg += f"• {c['param']}: {c['old']} ➡️ {c['new']}\n  <i>Reason: {c['reason']}</i>\n"
                    
                    self.monitor.telegram.send_message(msg, priority='high')
                    print(f"✅ Adapted {len(changes)} parameters.")
                
                db.set_system_state("last_adaptive_review", today_str)
            else:
                print("✅ Today's adaptive review already completed.")

    def update_performance_stats(self):
        """Update daily performance statistics in DB"""
        try:
            current_balance = self.trader.get_portfolio_value()
            if current_balance <= 0 or self.starting_balance is None:
                return

            today = datetime.now().strftime("%Y-%m-%d")
            pnl_pct = ((current_balance - self.starting_balance) / self.starting_balance) * 100
            
            db.log_daily_performance({
                "date": today,
                "starting_capital": self.starting_balance,
                "ending_capital": current_balance,
                "trades_count": len(db.get_paper_positions()) if self.paper_mode else len(db.get_active_positions()),
                "win_rate": 0.0,
                "pnl_percent": pnl_pct
            })
            trading_logger.info(f"📈 Daily performance updated: {pnl_pct:.2f}% P&L")
        except Exception as e:
            trading_logger.error(f"Failed to update performance stats: {e}")

    def emergency_exit(self):
        """Emergency exit mode - close all positions immediately"""
        print_banner("EMERGENCY EXIT MODE")
        print("⚠️  WARNING: This will close ALL open positions at market price!")
        
        if not get_user_confirmation("Are you sure? (y/n): "):
            print("Emergency exit cancelled\n")
            return
        
        positions = self.trader.get_positions()
        if not positions:
            print("No open positions to close\n")
            return
        
        print(f"\nClosing {len(positions)} position(s)...\n")
        closed_count = self.trader.close_all_positions()
        print(f"\n✅ Closed {closed_count} out of {len(positions)} position(s)")
        log_emergency_exit("Manual emergency exit", closed_count, 0)


def main():
    # Graceful Shutdown Handler
    def signal_handler(sig, frame):
        print("\n\n⚠️  Received Shutdown Signal. Stopping gracefully...")
        trading_logger.info(f"Received signal {sig}. Stopping bot...")
        try:
            # Here we could close positions if needed, or just save state
            # For now, we just ensure clean exit
            trading_logger.info("✅ Bot stopped by system signal.")
        except Exception as e:
            trading_logger.error(f"Error during shutdown: {e}")
        sys.exit(0)

    import signal
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Automated Swing Trading Bot for Angel One",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py --scan          Scan for signals without trading
  python main.py --monitor       Monitor existing positions only
  python main.py --run           Full trading mode (scan + monitor + execute)
  python main.py --emergency     Emergency exit (close all positions)
  python main.py --scan --loop   Continuous scanning every 15 minutes
  python main.py --run --loop --interval 10  Trade loop every 10 minutes
        """
    )
    
    parser.add_argument('--scan', action='store_true', 
                       help='Scan for signals only (no trading)')
    parser.add_argument('--monitor', action='store_true',
                       help='Monitor existing positions only')
    parser.add_argument('--run', action='store_true',
                       help='Full trading mode')
    parser.add_argument('--emergency', action='store_true',
                       help='Emergency exit - close all positions')
    parser.add_argument('--loop', action='store_true',
                       help='Repeat scan/trade cycle until market close')
    parser.add_argument('--interval', type=int, default=config.LOOP_INTERVAL_MINUTES,
                       help=f'Minutes between loop cycles (default: {config.LOOP_INTERVAL_MINUTES})')
    parser.add_argument('--paper', action='store_true',
                       help='Run in Paper Trading simulation mode')
    
    args = parser.parse_args()
    
    if not any([args.scan, args.monitor, args.run, args.emergency]):
        parser.print_help()
        sys.exit(1)
    
    try:
        # Initialize bot
        bot = TradingBot(paper_mode=args.paper)
        
        if args.paper:
            print_banner("PAPER TRADING MODE ACTIVE")
            print("🧪 Virtual capital and positions will be used.")
            print("🚫 NO LIVE ORDERS WILL BE PLACED.\n")
        
        if not bot.initialize():
            sys.exit(1)
        
        # Run appropriate mode
        if args.emergency:
            bot.emergency_exit()
        elif args.loop:
            mode_fn = None
            if args.run:
                mode_fn = bot.run_trading_mode
            elif args.monitor:
                mode_fn = bot.run_monitor_mode
            else:
                mode_fn = bot.run_scan_mode
            
            cycle = 1
            while True:
                print(f"\n🔄 === CYCLE {cycle} ({datetime.now().strftime('%H:%M:%S')}) ===")
                mode_fn()
                
                if not is_market_hours():
                    print("\n🔒 Market closed. Stopping loop.")
                    break
                
                print(f"\n⏳ Next cycle in {args.interval} minutes... (Ctrl+C to stop)")
                _time.sleep(args.interval * 60)
                cycle += 1
        elif args.scan:
            bot.run_scan_mode()
        elif args.monitor:
            bot.run_monitor_mode()
        elif args.run:
            bot.run_trading_mode()
        
        print("✅ Bot execution completed\n")
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Bot interrupted by user")
        trading_logger.info("Bot interrupted by user (Ctrl+C)")
    except Exception as e:
        print(f"\n❌ Fatal error: {str(e)}\n")
        log_error("FATAL", "Bot crashed", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
