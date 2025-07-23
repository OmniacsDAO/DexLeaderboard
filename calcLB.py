#!/usr/bin/env python3
"""
Token Leaderboard – metric calculation & badge assignment
=========================================================

Run:
    python calcLB.py <csv-file | directory> [--total-supply 1e9]

• If <csv-file> is given, produce one leaderboard.
• If a directory is given, process every *_txs.csv inside it.

Outputs:
    lbData/<token>_lb.csv   (ready for the Streamlit dashboard)
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import numpy as np
import pandas as pd

# ------------------------------------------------------------------- CLI ----
cli = argparse.ArgumentParser()
cli.add_argument(
    "path", nargs="?", default="TxsData",
    help="CSV of on-chain swap / LP events, or a directory full of them (default: TxsData)"
)
cli.add_argument(
    "--total-supply", type=float, default=1_000_000_000,
    help="Total token supply (for whale badges)"
)
args = cli.parse_args()

RAINMAKER_PNL = 10_000
FOMO_GAP      = 20
PANIC_GAP     = 5
TOTAL_SUPPLY  = args.total_supply

# --------------------------------------------------------------- OUT DIR ----
OUT_DIR = Path("lbData")
OUT_DIR.mkdir(parents=True, exist_ok=True)

# ------------------------------------------------------------- UTILITIES ----
def mm(s: pd.Series) -> pd.Series:          # min-max 0-100
    return (100 * (s - s.min()) / (s.max() - s.min())) if s.nunique() > 1 else 0.0


def compute_leaderboard(df: pd.DataFrame) -> pd.DataFrame:
    # ---- standardise numeric cols & ordering
    for col in ["USD", "TOKEN", "USDC", "PRICE"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["TIMESTAMP"]  = pd.to_datetime(df["DATE"], unit="s", utc=True)
    df               = df.sort_values("TIMESTAMP").reset_index(drop=True)
    df["GLOBAL_SEQ"] = np.arange(len(df))

    # ---- per-wallet metrics
    rows = []
    for wallet, g in df.groupby("MAKER", sort=False):
        g = g.sort_values("TIMESTAMP")
        buys, sells = g[g.TYPE.eq("Buy")], g[g.TYPE.eq("Sell")]
        adds, rems  = g[g.TYPE.eq("Add")], g[g.TYPE.eq("Remove")]

        # Tallies
        tx_ct, buy_ct, sell_ct = len(g), len(buys), len(sells)
        bought, sold = buys["TOKEN"].sum(), sells["TOKEN"].sum()
        usd_in, usd_out = buys["USD"].sum(), sells["USD"].sum()

        # FIFO PnL
        lots, pnl, hold_sec, qty_sold = [], 0.0, 0.0, 0.0
        prof_sells = loss_sells = 0
        for _, row in pd.concat([buys, sells]).sort_values("TIMESTAMP").iterrows():
            if row.TYPE == "Buy":
                cost = (row.USD or 0) / row.TOKEN if row.TOKEN else (row.PRICE or 0)
                lots.append({"qty": row.TOKEN, "cost": cost, "ts": row.TIMESTAMP})
            else:
                qty, proceeds, cost_sum, hold_sum = row.TOKEN, row.USD or 0, 0.0, 0.0
                while qty > 0 and lots:
                    lot = lots[0]
                    pull = min(qty, lot["qty"])
                    cost_sum += pull * lot["cost"]
                    hold_sum += pull * (row.TIMESTAMP - lot["ts"]).total_seconds()
                    lot["qty"] -= pull
                    qty -= pull
                    if lot["qty"] == 0:
                        lots.pop(0)
                pnl += proceeds - cost_sum
                hold_sec += hold_sum
                qty_sold += row.TOKEN
                if proceeds - cost_sum >= 0:
                    prof_sells += 1
                else:
                    loss_sells += 1

        avg_hold_days = (hold_sec / qty_sold / 86400) if qty_sold else np.nan
        net_tokens    = bought - sold
        if net_tokens < 0:
            net_tokens = np.nan  # fully exited / airdrop dump

        # Gaps for fomo / panic
        gap_buy  = float(np.mean(np.diff(buys["GLOBAL_SEQ"]))) if buy_ct > 1 else np.nan
        gap_sell = float(np.mean(np.diff(sells["GLOBAL_SEQ"]))) if sell_ct > 1 else np.nan

        rows.append({
            "WALLET": wallet,
            "TX_COUNT": tx_ct,
            "BUY_COUNT": buy_ct,
            "SELL_COUNT": sell_ct,
            "TOKENS_BOUGHT": bought,
            "TOKENS_SOLD": sold,
            "NET_TOKENS": net_tokens,
            "USD_IN": usd_in,
            "USD_OUT": usd_out,
            "REAL_PROFIT_USD": pnl,
            "AVG_HOLD_DAYS": avg_hold_days,
            "NET_LP_TOKENS": adds["TOKEN"].sum() - rems["TOKEN"].sum(),
            "PROFIT_SELLS": prof_sells,
            "LOSS_SELLS": loss_sells,
            "AVG_GAP_BUYS": gap_buy,
            "AVG_GAP_SELLS": gap_sell,
        })

    dfm = pd.DataFrame(rows)

    # ---- scores
    dfm["EXPOSURE_SCR"]    = mm(dfm["NET_TOKENS"].fillna(0))
    dfm["ACTIVITY_SCR"]    = mm(dfm["TX_COUNT"])
    dfm["PERFORMANCE_SCR"] = mm(dfm["REAL_PROFIT_USD"])
    dfm["SUPPORT_SCR"]     = mm(dfm["NET_LP_TOKENS"].fillna(0))

    dfm["KARMA_SCORE"] = (
        0.30 * dfm["EXPOSURE_SCR"] +
        0.20 * dfm["ACTIVITY_SCR"] +
        0.25 * dfm["PERFORMANCE_SCR"] +
        0.25 * dfm["SUPPORT_SCR"]
    )

    # ---- badges
    def _badges(r):
        b = []
        if r.SELL_COUNT == 0:            b.append("True Hodler")
        if r.NET_LP_TOKENS > 0:          b.append("Liquidity Legend")
        if r.TX_COUNT >= 100:            b.append("Active Trader")
        if r.REAL_PROFIT_USD > 0:        b.append("In-the-Green")
        if r.REAL_PROFIT_USD >= RAINMAKER_PNL: b.append("Rainmaker")
        if r.AVG_GAP_BUYS and r.AVG_GAP_BUYS >= FOMO_GAP:  b.append("FOMO Foil")
        if r.AVG_GAP_SELLS and r.AVG_GAP_SELLS >= PANIC_GAP: b.append("Panic-Proof")

        # Whale tiers
        if pd.notna(r.NET_TOKENS):
            pct = r.NET_TOKENS / TOTAL_SUPPLY * 100
            if pct >= 5:       b.append("Kraken")
            elif pct >= 1:     b.append("Blue Whale")
            elif pct >= 0.1:   b.append("Mini Whale")
        return ", ".join(b)

    dfm["BADGES"] = dfm.apply(_badges, axis=1)

    return dfm.sort_values("KARMA_SCORE", ascending=False)


def output_path(csv_path: Path) -> Path:
    """lbData/<token>_lb.csv"""
    token = csv_path.stem.partition("_")[0]  # part before first underscore
    return OUT_DIR / f"{token.lower()}_lb.csv"

# ---------------------------------------------------------- ENTRY-POINT ----
p = Path(args.path)

if p.is_file():
    dfs = [(p, pd.read_csv(p))]
elif p.is_dir():
    csv_files = sorted(p.glob("*_txs.csv"))  # any *_txs.csv
    if not csv_files:
        sys.exit(f"❌ No *_txs.csv files found in {p}")
    dfs = [(f, pd.read_csv(f)) for f in csv_files]
else:
    sys.exit("❌ Path given is neither a file nor a directory")

for fpath, df in dfs:
    out = output_path(fpath)
    compute_leaderboard(df).to_csv(out, index=False)
    print(f"✅ {out} written.")
