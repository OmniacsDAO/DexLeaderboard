<p align="center">
  <img src="images/Tab1.png" alt="Dex Leaderboard banner" width="860">
</p>

# Dex Leaderboard

*Data-driven bragging rights for on-chain traders*

Dex Leaderboard pulls raw swap & LP events straight from **DexScreener**, crunches the numbers into badge-filled leaderboards, and serves them through a one-file Streamlit app.
If you run a community token like **\$IACS** (or any ERC-20), this repo gives you an out-of-the-box dashboard your holders can explore in minutes.

---

## Table of Contents

1. [Features](#features)
2. [Quick Start](#quick-start)
3. [Folder Layout](#folder-layout)
4. [Updating the Data Pipeline](#updating-the-data-pipeline)
5. [How the Badge Logic Works](#how-the-badge-logic-works)
6. [Customization Tips](#customization-tips)
7. [Troubleshooting](#troubleshooting)
8. [Contributing](#contributing)

---

## Features

* **One-command scraper** – pulls historic swap data (update or deep-resume modes).
* **Metric engine** – calculates PnL, liquidity contribution, whale tiers & assigns fun badges.
* **Streamlit front-end** – interactive filters, wallet explorer & badge legend.
* **Stateless CSV workflow** – everything lives in `/TxsData` (raw) → `/lbData` (leaderboard).
* **Token-agnostic** – point the scraper at any pair address & you’re good.
* **Lightweight** – Python 3 + a handful of pip packages, no database required.

---

## Quick Start

```bash
# 1 – Clone & enter the repo
git clone https://github.com/OmniacsDAO/DexLeaderboard.git
cd DexLeaderboard

# 2 – (Optional) create a virtual env
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3 – Install dependencies
pip install -r requirements.txt  # pandas numpy streamlit web3 tqdm cloudscraper brotli …

# 4 – Pull the latest swaps (default “UPDATE” mode)
python scrapeSwaps.py

# 5 – Generate / refresh leaderboards
python calcLB.py TxsData --total-supply 1e9     # processes every *.csv inside

# 6 – Launch the dashboard
streamlit run dashboard.py
```

Open **[http://localhost:8501](http://localhost:8501)** and pick a CSV from the sidebar to explore.

---

## Folder Layout

```
DexLeaderboard/
├─ scrapeSwaps.py        # DexScreener history fetcher
├─ calcLB.py             # Metric calculation & badge assignment
├─ dashboard.py          # Streamlit app
├─ TxsData/              # Raw swap slices (.csv written by scraper)
│   └─ 20250723-093000/00000.bin …
├─ lbData/               # *_lb.csv files produced by calcLB.py
├─ images/Tab1.png       # README banner & dashboard tab image
└─ …
```

---

## Updating the Data Pipeline

| Step                         | Command                              | What it does                                        |
| ---------------------------- | ------------------------------------ | --------------------------------------------------- |
| **Scrape new swaps**         | `python scrapeSwaps.py`              | Grabs fresh slices until overlap (default UPDATE).  |
|                              | `python scrapeSwaps.py --resume`     | Digs **deeper** from the oldest swap already saved. |
| **Re-calculate leaderboard** | `python calcLB.py TxsData/<folder>`  | Writes `<input-stem>_lb.csv` into `lbData/`.        |
| **Refresh dashboard**        | Restart Streamlit or click **Rerun** | Loads the latest CSV automatically.                 |

---

## How the Badge Logic Works

`dashboard.py` holds the descriptions:

```python
BADGE_DESCRIPTIONS = {
    "True Hodler":      "Never sold any tokens.",
    "Liquidity Legend": "Provided net positive liquidity to the pool.",
    "Active Trader":    "Executed 100+ total transactions.",
    "In-the-Green":     "Realised overall profit > $0.",
    "Rainmaker":        "Realised profit ≥ $10 000.",
    "FOMO Farmer":      "Bought within 5 min of new ATH.",
}
```

Thresholds & calculations live in `calcLB.py` (pure Pandas):

* Realised & unrealised PnL per wallet
* Net liquidity added / removed
* Trade counts & timing vs ATH
* Whale tiers (set via `--total-supply`)

Feel free to extend or override.

---

## Customization Tips

| Want to…                       | Where to tweak                                                                                     |
| ------------------------------ | -------------------------------------------------------------------------------------------------- |
| Track a different token / pair | `PAIR = "<pair address>"` in **`scrapeSwaps.py`**                                                  |
| Add / edit badges              | `BADGE_DESCRIPTIONS` and logic in **`calcLB.py`**                                                  |
| Deploy publicly                | `streamlit run dashboard.py --server.port 80 --server.enableCORS false` behind Nginx, or Dockerise |
| Auto-refresh hourly            | Schedule both scripts with cron, systemd timer, or GitHub Actions                                  |

---

## Troubleshooting

| Issue                         | Fix                                                               |
| ----------------------------- | ----------------------------------------------------------------- |
| Blank dashboard               | No `*_lb.csv` in `lbData/`. Run `calcLB.py`.                      |
| `ModuleNotFoundError`         | `pip install -r requirements.txt`                                 |
| Scraper hits 429 / Cloudflare | Add `--delay 2` or retry later—DexScreener sometimes rate-limits. |

---

## Contributing

PRs welcome! Open issues for bugs or ideas.
Please lint with **ruff** + **black** before pushing.

---

> 🌍 **Code for the commons, powered by \$IACS.**
> Support public-goods innovation: `0x46e69Fa9059C3D5F8933CA5E993158568DC80EBf` (Base)
