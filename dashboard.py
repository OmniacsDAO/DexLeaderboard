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
import numpy as np
import pandas as pd
import streamlit as st
from base64 import b64encode

###############################################################################
# Config
###############################################################################
LB_DIR      = Path(__file__).with_name("lbData")         # Folder with leaderboard CSVs
LOGO_FILE   = Path(__file__).with_name("server_Icon.png")  # Logo shown top-left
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
    # Encode image → base64 so we can embed it in HTML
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

# 1) Pick a CSV from lbData --------------------------------------------------
if not LB_DIR.exists():
    st.sidebar.error("📂 Folder 'lbData' not found next to the dashboard script.")
    st.stop()

csv_paths = sorted(LB_DIR.glob("*.csv"))
if not csv_paths:
    st.sidebar.error("No CSV files found in 'lbData' – add some leaderboards and reload.")
    st.stop()

def pretty_name(path: Path) -> str:
    """
    Turn `blai_lb.csv` → `BLAI`, `iacs_lb.csv` → `IACS`,
    `2025-07-16_leaderboard.csv` → `2025-07-16`, etc.
    """
    stem = path.stem
    for suffix in ("_lb", "_leaderboard"):
        if stem.lower().endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return stem.upper()

display_names = [pretty_name(p) for p in csv_paths]

default_idx = next((i for i, p in enumerate(csv_paths) if pretty_name(p) == "IACS"), 0)

selected_display = st.sidebar.selectbox(
    "Select leaderboard file",
    display_names,
    index=default_idx,
)
selected_path = csv_paths[display_names.index(selected_display)]

###############################################################################
# Data loader
###############################################################################
@st.cache_data(show_spinner="Loading leaderboard…", ttl=600)
def load_leaderboard(file_path: Path) -> pd.DataFrame:
    """Load a leaderboard CSV and validate required columns."""
    if not file_path.exists():
        st.error(f"❌ File not found: {file_path.name}")
        st.stop()

    df = pd.read_csv(file_path)
    required = {"WALLET", "KARMA_SCORE", "BADGES"}
    missing  = required - set(df.columns)
    if missing:
        st.error(f"Missing columns in CSV: {', '.join(missing)}")
        st.stop()
    return df

lb: pd.DataFrame = load_leaderboard(selected_path)

# 2) Filters -----------------------------------------------------------------
min_score = st.sidebar.slider("Minimum Karma Score", 0, 100, 0,
                              help="Show only wallets with Karma ≥ this value")

badge_sets  = lb["BADGES"].fillna("").astype(str).str.split(", ")
all_badges  = sorted({b for sub in badge_sets for b in sub if b})
badge_filter = st.sidebar.multiselect("Filter by Badge", options=all_badges)

wallet_search = st.sidebar.text_input("Search wallet (prefix)")

###############################################################################
# Apply filters
###############################################################################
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
# Main UI
###############################################################################
st.title("🏅 Token Holder Leaderboard")

col1, col2, col3 = st.columns(3)
col1.metric("Wallets Displayed", len(filtered))
col2.metric("Total Wallets", len(lb))
col3.metric(
    "Avg Karma (shown)", f"{filtered['KARMA_SCORE'].mean():.1f}" if not filtered.empty else "–",
)

main_cols = [c for c in [
    "WALLET", "KARMA_SCORE", "BADGES", "TX_COUNT", "NET_TOKENS", "NET_LP_TOKENS",
    "REAL_PROFIT_USD", "AVG_HOLD_DAYS"
] if c in filtered.columns]

st.dataframe(
    filtered[main_cols],
    column_config={
        "KARMA_SCORE":     st.column_config.NumberColumn(label="Karma Score", format="%.1f"),
        "REAL_PROFIT_USD": st.column_config.NumberColumn(label="Realised PnL ($)", format="$%.2f"),
        "NET_TOKENS":      st.column_config.NumberColumn(format="%.0f"),
        "NET_LP_TOKENS":   st.column_config.NumberColumn(format="%.0f"),
    },
    use_container_width=True,
    height=600,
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
