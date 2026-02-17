import streamlit as st
import sqlite3
import pandas as pd
import time
import os
import plotly.express as px
from datetime import datetime, timedelta

# Page Configuration
st.set_page_config(
    page_title="Trading Bot Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
    <style>
    .metric-card {
        background-color: #1E1E1E;
        padding: 15px;
        border-radius: 10px;
        border: 1px solid #333;
    }
    .status-ok { color: #00FF00; font-weight: bold; }
    .status-warning { color: #xFFA500; font-weight: bold; }
    .status-error { color: #FF0000; font-weight: bold; }
    </style>
""", unsafe_allow_html=True)

DB_PATH = "cache/trading_system.db"

@st.cache_data(ttl=5) # Refresh every 5 seconds
def load_data():
    if not os.path.exists(DB_PATH):
        return None, None, None, None

    try:
        conn = sqlite3.connect(DB_PATH)
        
        # 1. Active Positions
        positions = pd.read_sql("SELECT * FROM positions WHERE is_active=1", conn)
        
        # 2. Daily Performance
        performance = pd.read_sql("SELECT * FROM daily_performance ORDER BY date DESC LIMIT 30", conn)
        
        # 3. System State (for heartbeat)
        try:
            system_state = pd.read_sql("SELECT * FROM system_state", conn)
            state_dict = dict(zip(system_state['key'], system_state['value']))
        except:
            state_dict = {}

        # 4. Recent Trades
        trades = pd.read_sql("SELECT * FROM trades ORDER BY exit_date DESC LIMIT 20", conn)
        
        conn.close()
        return positions, performance, state_dict, trades
    except Exception as e:
        st.error(f"Database Error: {e}")
        return None, None, None, None

def main():
    st.title("🤖 Trading Bot Command Center")
    
    positions, performance, state, trades = load_data()
    
    if positions is None:
        st.warning("⚠️ Waiting for Database Initialization...")
        time.sleep(2)
        st.rerun()
        return

    # --- Sidebar: System Health ---
    st.sidebar.header("System Status")
    
    # Check Heartbeat (Mock logic: check last db update or file modification)
    last_update = datetime.fromtimestamp(os.path.getmtime(DB_PATH))
    time_since_update = (datetime.now() - last_update).seconds
    
    if time_since_update < 300: # 5 mins
        st.sidebar.markdown('Status: <span class="status-ok">ONLINE 🟢</span>', unsafe_allow_html=True)
    else:
        st.sidebar.markdown(f'Status: <span class="status-error">OFFLINE 🔴</span> (Last active: {time_since_update}s ago)', unsafe_allow_html=True)
    
    st.sidebar.divider()
    
    # Market State
    market_state = state.get("market_state", "NORMAL")
    if market_state == "NORMAL":
        st.sidebar.markdown(f"Market Mode: **{market_state}** ✅")
    else:
        st.sidebar.markdown(f"Market Mode: **{market_state}** ⚠️")

    # Metrics
    if not performance.empty:
        curr_balance = performance.iloc[0]['ending_capital']
        st.sidebar.metric("Current Balance", f"₹{curr_balance:,.2f}")
        
    st.sidebar.metric("Active Positions", len(positions))
    
    # --- Main Dashboard ---
    
    # 1. LIVE POSITIONS
    st.subheader("📊 Active Positions")
    if not positions.empty:
        # Calculate approximate P&L (Mocking current price if unknown, real app would fetch live price)
        # For dashboard display, we assume DB has somewhat recent prices or we just show entry
        
        display_cols = ['symbol', 'entry_price', 'quantity', 'peak_price', 'stop_loss', 'sector']
        st.dataframe(positions[display_cols], use_container_width=True)
    else:
        st.info("No active positions. Scanning for opportunities...")

    # 2. PERFORMANCE CHARTS
    st.divider()
    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📈 Equity Curve")
        if not performance.empty:
            fig = px.line(performance, x='date', y='ending_capital', title='Daily Account Balance')
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.write("No performance data yet.")
            
    with col2:
        st.subheader("📉 Drawdown Analysis")
        if not performance.empty:
            # Simple drawdown calc
            equity = performance.sort_values('date')['ending_capital'].values
            peak = 0
            drawdowns = []
            for val in equity:
                if val > peak: peak = val
                dd = (peak - val) / peak if peak > 0 else 0
                drawdowns.append(dd * 100)
            
            dd_df = pd.DataFrame({'date': performance.sort_values('date')['date'], 'drawdown_pct': drawdowns})
            fig_dd = px.area(dd_df, x='date', y='drawdown_pct', title='Drawdown (%)')
            st.plotly_chart(fig_dd, use_container_width=True)

    # 3. RECENT TRADES
    st.divider()
    st.subheader("📜 Recent Closed Trades")
    if not trades.empty:
        st.dataframe(trades[['symbol', 'entry_date', 'exit_date', 'pnl', 'reason', 'win_rate']], use_container_width=True)

    # Auto-refresh
    time.sleep(1)
    st.rerun()

if __name__ == "__main__":
    main()
