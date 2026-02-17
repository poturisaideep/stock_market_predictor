import pandas as pd
import numpy as np
import yfinance as yf
import matplotlib.pyplot as plt
from scipy.stats import percentileofscore
import os
import sys
from datetime import datetime, timedelta
import config
from scanner import RankingEngine

# ============================================================================
# PERFORMANCE ANALYTICS
# ============================================================================

def calculate_indian_costs(qty, price, side="BUY", slippage_rate=0.001):
    """
    Realistic Indian Brokerage & Tax Model (Delivery)
    """
    total_value = qty * price
    
    # 1. Brokerage (Fixed per leg)
    brokerage = 20.0
    
    # 2. STT (0.1% for Delivery)
    stt = total_value * 0.001
    
    # 3. Exchange Transaction Charges (NSE: 0.00325%)
    exchange_charges = total_value * 0.0000325
    
    # 4. GST (18% on Brokerage + Transaction Charges)
    gst = (brokerage + exchange_charges) * 0.18
    
    # 5. SEBI Charges (0.0001%)
    sebi_charges = total_value * 0.000001
    
    # 6. Stamp Duty (0.015% on BUY side only)
    stamp_duty = (total_value * 0.00015) if side == "BUY" else 0
    
    # 7. Slippage (Configurable)
    slippage = total_value * slippage_rate
    
    total_fees = brokerage + stt + exchange_charges + gst + sebi_charges + stamp_duty
    return total_fees, slippage

def calculate_analytics(equity_curve, trades, initial_cap, type_label="NET"):
    if len(equity_curve) == 0: return {}
    
    # 1. CAGR
    years = len(equity_curve) / 252
    total_ret = (equity_curve.iloc[-1] / initial_cap)
    cagr = (total_ret ** (1/years) - 1) if years > 0 else 0
    
    # 2. Sharpe & Sortino
    returns_pct = equity_curve.pct_change().dropna()
    sharpe = (returns_pct.mean() / returns_pct.std()) * (252**0.5) if returns_pct.std() != 0 else 0
    
    neg_returns = returns_pct[returns_pct < 0]
    sortino = (returns_pct.mean() / neg_returns.std()) * (252**0.5) if len(neg_returns) > 0 and neg_returns.std() != 0 else 0
    
    # 3. Max Drawdown
    rolling_max = equity_curve.cummax()
    drawdown = (equity_curve - rolling_max) / rolling_max
    max_dd = drawdown.min()
    
    # 4. Trade Stats
    pnl = np.array([t['pnl'] for t in trades])
    win_rate = np.mean(pnl > 0) if len(pnl) > 0 else 0
    profit_factor = abs(pnl[pnl > 0].sum() / pnl[pnl < 0].sum()) if len(pnl[pnl < 0]) > 0 else float('inf')
    
    return {
        f'{type_label}_CAGR': cagr,
        f'{type_label}_Sharpe': sharpe,
        f'{type_label}_Sortino': sortino,
        f'{type_label}_MaxDrawdown': max_dd,
        f'{type_label}_WinRate': win_rate,
        f'{type_label}_ProfitFactor': profit_factor,
        f'{type_label}_FinalCapital': equity_curve.iloc[-1]
    }

# ============================================================================
# PORTFOLIO BACKTEST ENGINE
# ============================================================================

class PortfolioBacktester:
    def __init__(self, symbols, initial_capital=100000, pre_loaded_data=None, pre_loaded_idx=None):
        self.symbols = symbols
        self.initial_capital = initial_capital
        self.capital_gross = initial_capital
        self.capital_net = initial_capital
        self.total_fees = 0
        self.total_turnover = 0
        self.positions = {} # {symbol: {qty, entry, sl, peak, atr}}
        self.equity_gross = []
        self.equity_net = []
        self.trades_gross = []
        self.trades_net = []
        self.dates = []
        
        # Pre-loaded data for speed and reuse
        self.pre_loaded_data = pre_loaded_data
        self.pre_loaded_idx = pre_loaded_idx
        
        # Scanner for Ranking
        self.scanner = RankingEngine(trader=None) # Trader not needed for backtest

    def get_data(self, start_date):
        if self.pre_loaded_data is not None and self.pre_loaded_idx is not None:
            return self.pre_loaded_data, self.pre_loaded_idx
            
        print(f"📥 Downloading data for {len(self.symbols)} symbols...")
        data = {}
        for s in self.symbols:
            df = yf.download(s, start=start_date, auto_adjust=True, progress=False)
            if not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                data[s] = self.scanner.calculate_indicators(df)
        
        # Download Index for regime
        idx_data = yf.download(config.MARKET_INDEX_SYMBOL, start=start_date, auto_adjust=True, progress=False)
        if isinstance(idx_data.columns, pd.MultiIndex):
            idx_data.columns = idx_data.columns.get_level_values(0)
        idx_data['SMA200'] = idx_data['Close'].rolling(200).mean()
        
        return data, idx_data

    def run(self, start_date="2021-01-01", end_date=None):
        data, idx_data = self.get_data(start_date)
        
        # Get common dates
        all_dates = sorted(list(set.intersection(*[set(df.index) for df in data.values()])))
        
        # Filter by start_date and end_date
        all_dates = [d for d in all_dates if d >= pd.to_datetime(start_date)]
        if end_date:
            all_dates = [d for d in all_dates if d <= pd.to_datetime(end_date)]
            
        if not all_dates:
            return pd.Series(), pd.Series(), [], []

        print(f"🎬 Starting simulation from {all_dates[0].date()} to {all_dates[-1].date()}")
        
        for date in all_dates:
            # 1. Update Market Regime
            regime = "BEAR"
            if date in idx_data.index:
                idx_row = idx_data.loc[date]
                if idx_row['Close'] > idx_row['SMA200']: regime = "BULL"
            
            # 2. Portfolio Value Tracking
            pos_value_gross = 0
            pos_value_net = 0
            
            for symbol, pos in list(self.positions.items()):
                df = data[symbol]
                if date in df.index:
                    row = df.loc[date]
                    current_price = row['Close']
                    pos_value_gross += pos['qty'] * current_price
                    pos_value_net += pos['qty'] * current_price
                    
                    # Update Peak and SL
                    if row['High'] > pos['peak']:
                        pos['peak'] = row['High']
                        new_sl = pos['peak'] - (row['ATR'] * config.TRAILING_SL_ATR_MULT)
                        if new_sl > pos['sl']: pos['sl'] = new_sl
                    
                    # Check Exit
                    exit_reason = None
                    if row['Open'] <= pos['sl']: 
                        exit_price = row['Open']
                        exit_reason = "Gap Down SL"
                    elif row['Low'] <= pos['sl']:
                        exit_price = pos['sl']
                        exit_reason = "Stop Loss"
                    
                    if exit_reason:
                        # Gross PnL
                        pnl_gross = (exit_price - pos['entry']) * pos['qty']
                        self.capital_gross += (pos['qty'] * exit_price)
                        self.trades_gross.append({'pnl': pnl_gross})
                        
                        # Net PnL (including fees and slippage)
                        fees, slippage = calculate_indian_costs(pos['qty'], exit_price, side="SELL")
                        exit_price_net = exit_price - (slippage / pos['qty'])
                        pnl_net = (exit_price_net - pos['entry_net']) * pos['qty'] - fees
                        
                        holding_period = (date - pos['entry_date']).days
                        
                        self.capital_net += (pos['qty'] * exit_price - fees - slippage)
                        self.total_fees += fees
                        self.total_turnover += (pos['qty'] * exit_price)
                        self.trades_net.append({
                            'symbol': symbol,
                            'pnl': pnl_net,
                            'holding_days': holding_period,
                            'entry_date': pos['entry_date'],
                            'exit_date': date
                        })
                        
                        del self.positions[symbol]
            
            self.equity_gross.append(self.capital_gross + pos_value_gross)
            self.equity_net.append(self.capital_net + pos_value_net)
            self.dates.append(date)
            
            # 3. Scanning and Entry (Only in BULL regime)
            if regime == "BULL" and len(self.positions) < config.MAX_CONCURRENT_TRADES:
                scored_stocks = []
                universe_returns = []
                
                # Pre-calculate universe returns for momentum ranking
                eligible_symbols = [s for s in self.symbols if s not in self.positions and date in data[s].index]
                for s in eligible_symbols:
                    row = data[s].loc[date]
                    if not pd.isna(row['Ret_3M']):
                        universe_returns.append(row['Ret_3M'])
                
                # Score them
                for s in eligible_symbols:
                    df = data[s].loc[:date]
                    if len(df) < 200: continue
                    score = self.scanner.calculate_composite_score(df, universe_returns)
                    
                    if score >= config.MIN_SCORE_THRESHOLD:
                        row = df.iloc[-1]
                        # Professional Liquidity Metric
                        avg_vol = df['Volume'].rolling(20).mean().iloc[-1]
                        
                        scored_stocks.append({
                            'symbol': s,
                            'score': score,
                            'price': row['Close'],
                            'atr': row['ATR'],
                            'avg_volume': avg_vol
                        })
                
                # Pick Top Picks
                top_picks = sorted(scored_stocks, key=lambda x: x['score'], reverse=True)
                
                for pick in top_picks:
                    if len(self.positions) >= config.MAX_CONCURRENT_TRADES: break
                    
                    # 1. Expected Value Filter
                    # reward = ATR * TP_MULT, total_costs = buy_fees + buy_slip + sell_fees + sell_slip
                    # To pass: reward > config.EXPECTED_REWARD_MULT * (Total Costs / Qty)
                    # For simplicity, we calculate costs for one share first to estimate the hurdle.
                    one_share_buy_fees, one_share_buy_slip = calculate_indian_costs(1, pick['price'], side="BUY")
                    one_share_sell_fees, one_share_sell_slip = calculate_indian_costs(1, pick['price'] + (pick['atr'] * config.TAKE_PROFIT_ATR_MULT), side="SELL")
                    total_one_share_costs = one_share_buy_fees + one_share_buy_slip + one_share_sell_fees + one_share_sell_slip
                    
                    projected_reward = pick['atr'] * config.TAKE_PROFIT_ATR_MULT
                    
                    if projected_reward < config.EXPECTED_REWARD_MULT * total_one_share_costs:
                        continue # Skip low-conviction/expensive setup
                    
                    # 2. Portfolio exposure check
                    total_net_value = self.capital_net + pos_value_net
                    risk_per_trade = total_net_value * config.RISK_PER_TRADE_PERCENT
                    sl_dist = pick['atr'] * config.STOP_LOSS_ATR_MULT
                    qty = int(risk_per_trade // sl_dist)
                    
                    investment = qty * pick['price']
                    
                    # 4. Liquidity Cap: Max 0.5% of Average Daily Volume
                    liquidity_cap_qty = int(pick['avg_volume'] * 0.005)
                    if qty > liquidity_cap_qty:
                        qty = liquidity_cap_qty
                        investment = qty * pick['price']

                    if investment > total_net_value * 0.25: # Max 25% single cap
                        investment = total_net_value * 0.25
                        qty = int(investment // pick['price'])
                    
                    if qty > 0 and self.capital_net >= investment + 100: # Buffer for fees
                        # BUY Side Costs
                        fees, slippage = calculate_indian_costs(qty, pick['price'], side="BUY")
                        entry_price_net = pick['price'] + (slippage / qty)
                        
                        self.positions[pick['symbol']] = {
                            'qty': qty,
                            'entry': pick['price'],
                            'entry_net': entry_price_net,
                            'sl': pick['price'] - (pick['atr'] * config.STOP_LOSS_ATR_MULT),
                            'peak': pick['price'],
                            'atr': pick['atr'],
                            'entry_date': date
                        }
                        self.capital_gross -= (qty * pick['price'])
                        self.capital_net -= (qty * pick['price'] + fees + slippage)
                        self.total_fees += fees
                        self.total_turnover += (qty * pick['price'])
        
        print("🏁 Simulation Complete.")
        return pd.Series(self.equity_gross, index=self.dates), pd.Series(self.equity_net, index=self.dates), self.trades_gross, self.trades_net

class WalkForwardValidator:
    def __init__(self, symbols, train_years=2, test_months=6):
        self.symbols = symbols
        self.train_days = train_years * 365
        self.test_days = test_months * 30
        self.results = []

    def validate(self, start_date="2018-01-01"):
        # 1. Download ALL data once for efficiency
        print(f"🔍 Initializing Walk-Forward Validation (Pre-loading universe)...")
        bt_init = PortfolioBacktester(self.symbols)
        data, idx_data = bt_init.get_data(start_date)
        
        if not data: return
        
        all_dates = sorted(list(set.intersection(*[set(df.index) for df in data.values()])))
        curr_start = all_dates[0]
        
        while True:
            train_end = curr_start + timedelta(days=self.train_days)
            test_end = train_end + timedelta(days=self.test_days)
            
            if test_end > all_dates[-1]:
                break
                
            print(f"\n🔄 Running Window: Train ({curr_start.date()} to {train_end.date()}) | Test ({train_end.date()} to {test_end.date()})")
            
            # 2. Run In-Sample
            bt_is = PortfolioBacktester(self.symbols, initial_capital=100000, pre_loaded_data=data, pre_loaded_idx=idx_data)
            equity_gross_is, equity_net_is, trades_gross_is, trades_net_is = bt_is.run(start_date=curr_start, end_date=train_end)
            stats_is = calculate_analytics(equity_net_is, trades_net_is, 100000, "IS")
            
            # 3. Run Out-of-Sample (Start with IS final capital)
            oos_cap = equity_net_is.iloc[-1] if not equity_net_is.empty else 100000
            bt_oos = PortfolioBacktester(self.symbols, initial_capital=oos_cap, pre_loaded_data=data, pre_loaded_idx=idx_data)
            equity_gross_oos, equity_net_oos, trades_gross_oos, trades_net_oos = bt_oos.run(start_date=train_end, end_date=test_end)
            stats_oos = calculate_analytics(equity_net_oos, trades_net_oos, oos_cap, "OOS")
            
            # 3. Stability Check
            is_sharpe = stats_is.get('IS_Sharpe', 0)
            oos_sharpe = stats_oos.get('OOS_Sharpe', 0)
            sharpe_ratio = oos_sharpe / is_sharpe if is_sharpe > 0 else 0
            
            # Turnover Stability (OOS Turnover vs IS Turnover normalized by days)
            is_turnover_rate = bt_is.total_turnover / self.train_days
            oos_turnover_rate = bt_oos.total_turnover / self.test_days
            turnover_stability = oos_turnover_rate / is_turnover_rate if is_turnover_rate > 0 else 0
            
            stability = "STABLE"
            if sharpe_ratio < 0.70: # Drop > 30%
                stability = "UNSTABLE 🚩"
            
            self.results.append({
                'window': f"{train_end.year}H{1 if train_end.month <= 6 else 2}",
                'is_cagr': stats_is.get('IS_CAGR', 0),
                'oos_cagr': stats_oos.get('OOS_CAGR', 0),
                'is_sharpe': is_sharpe,
                'oos_sharpe': oos_sharpe,
                'stability_ratio': sharpe_ratio,
                'turnover_stability': turnover_stability,
                'stability': stability
            })
            
            # Roll forward by test window
            curr_start = curr_start + timedelta(days=self.test_days)

    def report(self):
        print("\n" + "="*100)
        print("      WALK-FORWARD VALIDATION REPORT")
        print("="*100)
        print(f"{'Window':10} | {'IS CAGR':10} | {'OOS CAGR':10} | {'IS Sharpe':10} | {'OOS Sharpe':10} | {'S-Ratio':7} | {'T-Stab':7} | {'Status'}")
        print("-" * 100)
        for r in self.results:
            print(f"{r['window']:10} | {r['is_cagr']:10.2%} | {r['oos_cagr']:10.2%} | {r['is_sharpe']:10.2f} | {r['oos_sharpe']:10.2f} | {r['stability_ratio']:7.2f} | {r['turnover_stability']:7.2f} | {r['stability']}")
        print("="*100)

def perform_deep_analysis(trades):
    if not trades: return
    
    df = pd.DataFrame(trades)
    avg_holding = df['holding_days'].mean()
    short_term_exits = len(df[df['holding_days'] <= 5])
    
    # Edge Decay calculation (PnL vs Holding Period)
    decay = df.groupby('holding_days')['pnl'].mean()
    
    print("\n" + "="*50)
    print("      DEEP CHURN & EDGE ANALYSIS")
    print("="*50)
    print(f"Avg Holding Period   : {avg_holding:.1f} days")
    print(f"Short-term Exits (<=5d): {short_term_exits} ({short_term_exits/len(df):.1%})")
    print("\nEdge Decay (Average PnL by Holding Time):")
    for days, pnl in decay.head(10).items():
        print(f"  Day {days:2}: ₹{pnl:9,.2f}")
    print("="*50)
        

# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    # Multi-asset test (Nifty 50 subset)
    test_universe = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
        "BHARTIARTL.NS", "SBIN.NS", "LICI.NS", "ITC.NS", "LT.NS",
        "BAJFINANCE.NS", "ADANIENT.NS", "MARUTI.NS", "TITAN.NS", "AXISBANK.NS",
        "SUNPHARMA.NS", "ADANIPORTS.NS", "ULTRACEMCO.NS", "ASIANPAINT.NS", "KOTAKBANK.NS"
    ]
    
    # Walk-Forward Validation Mode
    if "--validate" in sys.argv:
        validator = WalkForwardValidator(test_universe)
        validator.validate(start_date="2018-01-01")
        validator.report()
        sys.exit()

    bt = PortfolioBacktester(test_universe, initial_capital=100000)
    equity_gross, equity_net, trades_gross, trades_net = bt.run(start_date="2022-01-01")
    
    perform_deep_analysis(trades_net)
    
    stats_gross = calculate_analytics(equity_gross, trades_gross, 100000, "GROSS")
    stats_net = calculate_analytics(equity_net, trades_net, 100000, "NET")
    
    print("\n" + "="*50)
    print("      PROFESSIONAL COST-AWARE BACKTEST")
    print("="*50)
    print(f"{'Metric':20} | {'Gross':12} | {'Net':12}")
    print("-" * 50)
    
    metrics = ['CAGR', 'Sharpe', 'Sortino', 'MaxDrawdown', 'WinRate', 'ProfitFactor', 'FinalCapital']
    for m in metrics:
        gross_v = stats_gross[f'GROSS_{m}']
        net_v = stats_net[f'NET_{m}']
        
        if 'Rate' in m or 'Max' in m or 'CAGR' in m:
            print(f"{m:20} | {gross_v:12.2%} | {net_v:12.2%}")
        elif 'Capital' in m:
            print(f"{m:20} | ₹{gross_v:11,.2f} | ₹{net_v:11,.2f}")
        else:
            print(f"{m:20} | {gross_v:12.2f} | {net_v:12.2f}")
            
    print("-" * 50)
    print(f"Total Turnover     : ₹{bt.total_turnover:,.2f}")
    print(f"Total Fees Paid    : ₹{bt.total_fees:,.2f}")
    
    gross_pnl = equity_gross.iloc[-1] - 100000
    if gross_pnl > 0:
        print(f"Fees as % of Profit: {bt.total_fees / gross_pnl:.2%}")
    print("="*50)
    
    # Generate Research Report
    with open("Research_Summary.md", "w") as f:
        f.write("# Quantitative Research Report: Cost-Aware System\n\n")
        f.write("## 1. Performance Comparison (Gross vs Net)\n")
        f.write("| Metric | Gross | Net |\n")
        f.write("| :--- | :--- | :--- |\n")
        for m in metrics:
            gv = stats_gross[f'GROSS_{m}']
            nv = stats_net[f'NET_{m}']
            if 'Rate' in m or 'Max' in m or 'CAGR' in m:
                f.write(f"| {m} | {gv:.2%} | {nv:.2%} |\n")
            elif 'Capital' in m:
                f.write(f"| {m} | ₹{gv:,.2f} | ₹{nv:,.2f} |\n")
            else:
                f.write(f"| {m} | {gv:.2f} | {nv:.2f} |\n")
        
        f.write(f"\n## 2. Cost Analysis\n")
        f.write(f"- **Total Turnover:** ₹{bt.total_turnover:,.2f}\n")
        f.write(f"- **Total Fees & Taxes:** ₹{bt.total_fees:,.2f}\n")
        if gross_pnl > 0:
            f.write(f"- **Fees as % of Gross Profit:** {bt.total_fees / gross_pnl:.2%}\n")
        
    print("\n✅ Research_Summary.md generated.")
    
    plt.figure(figsize=(12,6))
    plt.plot(equity_gross, label="Gross Equity")
    plt.plot(equity_net, label="Net Equity (After Costs)")
    plt.title("Portfolio Equity Curve - Gross vs Net")
    plt.ylabel("Portfolio Value (₹)")
    plt.legend()
    plt.grid(True)
    plt.savefig("Equity_Curve.png")
    print("✅ Equity_Curve.png generated.")
