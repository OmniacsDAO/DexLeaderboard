"""
Token Leaderboard Dashboard (Viewer-Only)
========================================
Displays pre-computed leaderboards found in an adjacent **lbData/** folder.
Choose a CSV in the sidebar dropdown to explore it with interactive filters
and a badge legend.

Run
----
1.  pip install streamlit pandas numpy
2.  streamlit run dashboard.py

Folder Layout
-------------
(dashboard.py)          (server_Icon.png)  👈 logo file
└── lbData/
    ├── 2025-07-16_leaderboard.csv
    ├── my_snapshot.csv
    └── …
"""

from pathlib import Path
import pandas as pd
import streamlit as st
from base64 import b64encode

###############################################################################
# Config
###############################################################################
LB_DIR      = Path(__file__).with_name("lbData")
LOGO_FILE   = Path(__file__).with_name("server_Icon.png")
BADGE_DESCRIPTIONS = {
    "True Hodler":      "Never sold any tokens.",
    "Liquidity Legend": "Provided net positive liquidity to the pool.",
    "Active Trader":    "Executed 100+ total transactions.",
    "In-the-Green":     "Realised overall profit > $0.",
    "Rainmaker":        "Realised profit ≥ $10 000.",
    "FOMO Foil":        "Average 20+ other buys between own buys (patient buyer).",
    "Panic-Proof":      "Average 5+ other sells between own sells (steady seller).",
    "Mini Whale":       "Holds ≥ 0.1 % of total supply.",
    "Blue Whale":       "Holds ≥ 1 % of total supply.",
    "Kraken":           "Holds ≥ 5 % of total supply.",
    "Long Hauler":      "Average hold time per sold token > 30 days.",
    "Quick Flipper":    "Average hold time per sold token < 1 day.",
    "Buy Enthusiast":   "≥ 10 buys and ≤ 1 sell.",
    "Sell Minimalist":  "Buys tokens but rarely or never sells.",
    "Loss Leader":      "Realised overall profit < 0.",
}

st.set_page_config(page_title="Token Leaderboard", layout="wide")

###############################################################################
# Sidebar – logo + file selector & filters
###############################################################################
if LOGO_FILE.exists():
    encoded = b64encode(LOGO_FILE.read_bytes()).decode()
    st.sidebar.markdown(
        f"""
        <div style="display:flex; justify-content:center; margin-bottom:0.5rem;">
            <img src="data:image/png;base64,{encoded}" width="120">
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    st.sidebar.warning("Logo file 'server_Icon.png' not found next to dashboard.py")

st.sidebar.title("Leaderboard Viewer")

if not LB_DIR.exists():
    st.sidebar.error("📂 Folder 'lbData' not found next to the dashboard script.")
    st.stop()

csv_paths = sorted(LB_DIR.glob("*.csv"))
if not csv_paths:
    st.sidebar.error("No CSV files found in 'lbData' – add some leaderboards and reload.")
    st.stop()

def pretty_name(path: Path) -> str:
    stem = path.stem
    for suffix in ("_lb", "_leaderboard"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return stem.upper()

display_names = [pretty_name(p) for p in csv_paths]
default_idx = next((i for i, p in enumerate(csv_paths) if pretty_name(p) == "IACS"), 0)

# Use session state to preserve selection
if "selected_display" not in st.session_state:
    st.session_state.selected_display = display_names[default_idx]

selected_display = st.sidebar.selectbox(
    "Select leaderboard file",
    display_names,
    index=display_names.index(st.session_state.selected_display)
)
st.session_state.selected_display = selected_display
selected_path = csv_paths[display_names.index(selected_display)]

###############################################################################
# Data loader
###############################################################################
@st.cache_data(show_spinner="Loading leaderboard…", ttl=600)
def load_leaderboard(file_path: Path) -> pd.DataFrame:
    if not file_path.exists():
        st.error(f"❌ File not found: {file_path.name}")
        st.stop()

    df = pd.read_csv(file_path)
    required = {"WALLET", "KARMA_SCORE", "BADGES"}
    missing  = required - set(df.columns)
    if missing:
        st.error(f"Missing columns in CSV: {', '.join(missing)}")
        st.stop()
    
    df.fillna({
        "REAL_PROFIT_USD": 0,
        "NET_TOKENS": 0,
        "NET_LP_TOKENS": 0,
        "TX_COUNT": 0,
        "AVG_HOLD_DAYS": 0
    }, inplace=True)
    
    # Ensure numeric types for calculations
    for col in ["KARMA_SCORE", "REAL_PROFIT_USD", "NET_TOKENS", "NET_LP_TOKENS", "TX_COUNT", "AVG_HOLD_DAYS"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)
    
    return df

lb: pd.DataFrame = load_leaderboard(selected_path)

###############################################################################
# Filters
###############################################################################
min_score = st.sidebar.slider("Minimum Karma Score", 0, 100, 0,
                              help="Show only wallets with Karma ≥ this value")

badge_sets  = lb["BADGES"].fillna("").astype(str).str.split(", ")
all_badges  = sorted({b for sub in badge_sets for b in sub if b})
badge_filter = st.sidebar.multiselect("Filter by Badge", options=all_badges)

wallet_search = st.sidebar.text_input("Search wallet (prefix)")

filtered = lb.copy()
if min_score:
    filtered = filtered[filtered.KARMA_SCORE >= min_score]
if badge_filter:
    filtered = filtered[
        filtered.BADGES.fillna("").apply(lambda x: any(b in x for b in badge_filter))
    ]
if wallet_search:
    filtered = filtered[filtered.WALLET.str.startswith(wallet_search.lower())]

filtered = filtered.sort_values("KARMA_SCORE", ascending=False).reset_index(drop=True)

###############################################################################
# Helper – numbers format
###############################################################################
def num_format(num):
    num = float(num)
    if abs(num) >= 1_000_000_000:
        return f"{num/1_000_000_000:.1f}B"
    elif abs(num) >= 1_000_000:
        return f"{num/1_000_000:.1f}M"
    elif abs(num) >= 1_000:
        return f"{num/1_000:.1f}k"
    else:
        return f"{num:.0f}"

###############################################################################
# Main UI
###############################################################################
st.title("🏅 Token Holder Leaderboard")

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Wallets Displayed", f"{len(filtered):,}")
col2.metric("Total Wallets", f"{len(lb):,}")
col3.metric(
    "Avg Karma (shown)",
    f"{filtered['KARMA_SCORE'].mean():.1f}" if not filtered.empty else "–"
)
col4.metric(
    "Total Realised PnL ($)",
    f"${num_format(filtered['REAL_PROFIT_USD'].sum())}"
)
col5.metric(
    "Total Net Tokens",
    num_format(filtered['NET_TOKENS'].sum())
)

main_cols = [c for c in [
    "WALLET", "KARMA_SCORE", "BADGES", "TX_COUNT", "NET_TOKENS", "NET_LP_TOKENS",
    "REAL_PROFIT_USD", "AVG_HOLD_DAYS"
] if c in filtered.columns]

if filtered.empty:
    st.warning("No wallets match the selected filters. Adjust filters or choose another CSV.")
else:

    # Conditional styling function
    def style_row(row):
        styles = []
        for col in row.index:
            if col == "REAL_PROFIT_USD":
                try:
                    val = float(row[col])
                except:
                    val = 0
                if val > 0:
                    styles.append("color: green")
                elif val < 0:
                    styles.append("color: red")
                else:
                    styles.append("")
            elif row.name == 0:
                styles.append("background-color: gold")
            elif row.name == 1:
                styles.append("background-color: silver")
            elif row.name == 2:
                styles.append("background-color: #cd7f32")  # Bronze
            else:
                styles.append("")
        return styles

    st.dataframe(
        filtered[main_cols]
            .style
            .apply(style_row, axis=1)
            .format({
                "REAL_PROFIT_USD": "${:,.2f}",
                "NET_TOKENS": "{:,.0f}",
                "NET_LP_TOKENS": "{:,.0f}"
            }),
        use_container_width=True,
        height=600,
    )

    # -----------------------------
    # Top 5 Wallets Summary (under main table)
    # -----------------------------
    st.subheader("🏆 Top 5 Wallets Summary")
    top5 = filtered.sort_values("REAL_PROFIT_USD", ascending=False).head(5).copy()
    top5["REAL_PROFIT_USD"] = top5["REAL_PROFIT_USD"].apply(lambda x: f"${x:,.2f}")
    top5["NET_TOKENS"] = top5["NET_TOKENS"].apply(lambda x: f"{x:,.0f}")
    st.dataframe(
        top5[["WALLET", "KARMA_SCORE", "REAL_PROFIT_USD", "NET_TOKENS"]],
        use_container_width=True,
        height=250,
    )

    # -----------------------------
    # Badge Counts Table
    # -----------------------------
    st.subheader("🏅 Badge Counts")
    all_badges_list = [badge for sublist in filtered["BADGES"].fillna("").str.split(", ") for badge in sublist if badge]
    badge_counts = pd.Series(all_badges_list).value_counts().reset_index()
    badge_counts.columns = ["Badge", "Wallet Count"]
    st.dataframe(badge_counts, use_container_width=True, height=250)

    # Download filtered CSV
    csv = filtered.to_csv(index=False).encode()
    st.download_button(
        label="⬇️ Download Filtered Leaderboard CSV",
        data=csv,
        file_name=f"{selected_display}_filtered.csv",
        mime="text/csv"
    )

with st.expander("Badge legend"):
    for badge, desc in BADGE_DESCRIPTIONS.items():
        st.markdown(f"**{badge}** – {desc}")

with st.expander("See full leaderboard CSV"):
    st.dataframe(lb, use_container_width=True)

st.markdown(
    "⚡ Fueling public goods with "
    "[**$IACS**](https://dexscreener.com/base/0xd4d742cc8f54083f914a37e6b0c7b68c6005a024) "
    "— Get involved: `0x46e69Fa9059C3D5F8933CA5E993158568DC80EBf` (Base)"
)
