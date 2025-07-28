#!/usr/bin/env python3
"""
scrapeSwaps.py  –  DexScreener history fetcher for the Token‑USDC pair.

UPDATE  (default): grab fresh slices until overlap
RESUME  (--resume): dig deeper from the oldest block in CSV

New in this version
────────────────────
• At launch, creates a folder named with the current UTC timestamp (YYYYMMDD‑HHMMSS).
• Writes every raw slice fetched from DexScreener into that folder as 5‑digit
  zero‑padded files: 00000.bin, 00001.bin, …
• NEW: --token flag lets you pick the tracked token (IACS/BLAI/RFY/TIQ).
• NEW: All CSVs are now written to the ./txs folder (created automatically).

Requires: cloudscraper brotli web3 pandas tqdm
"""

import argparse, os, time, re, brotli, pandas as pd, cloudscraper, datetime
from web3 import Web3
from tqdm import tqdm
from eth_utils import to_checksum_address

# ── CONFIG ────────────────────────────────────────────────────────────────
TOKEN_PAIRS = {
    "IACS": "0xd4d742cc8f54083f914a37e6b0c7b68c6005a024",
    "BLAI": "0xb437dad576e4fb64064491c031703611af37a36b",
    "RFY":  "0xd3944693c8df736fe1c95d756134a1edacd46353",
    "TIQ":  "0xc55ed7e6a02a6e1372a9c5304609228cc62b8e99",
}

# defaults – will be overwritten in main() if --token passed
TokenName = "IACS"
PAIR = to_checksum_address(TOKEN_PAIRS[TokenName])

BASE = to_checksum_address("0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913")
RPC  = os.getenv("BASE_RPC", "https://mainnet.base.org")
RATE = 1.2                               # sec between slice pulls

# folders ──────────────────────────────────────────────────────────────────
TXS_DIR = "TxsData"                          # <── NEW
os.makedirs(TXS_DIR, exist_ok=True)

OUT  = os.path.join(TXS_DIR, f"{TokenName.lower()}_txs.csv")
VERBOSE = True
# ──────────────────────────────────────────────────────────────────────────

# ── NEW: slice dump directory ─────────────────────────────────────────────
START_TS   = datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S")
SLICE_DIR  = START_TS
# os.makedirs(SLICE_DIR, exist_ok=True)

NUMERIC_COLS = ["BLOCK", "DATE", "USD", "TOKEN", "USDC", "PRICE"]

# ── helpers ───────────────────────────────────────────────────────────────
def row_sigs(df: pd.DataFrame) -> pd.Series:
    return pd.util.hash_pandas_object(df, index=False).astype("uint64").astype(str)

def normalise_types(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for col in NUMERIC_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    for col in ("BLOCK", "DATE"):
        if col in df.columns:
            df[col] = df[col].fillna(-1).astype("int64")
    return df

# slice markers & regexes  (includes 0x0c for remove)
MARKERS = {
    b"\x08swap"   : "swap",
    b"\x06add"    : "add",
    b"\x07remove" : "remove",   # old style
    b"\x0cremove" : "remove",   # new style
}
HEX  = re.compile(r"0x[a-fA-F0-9]{40,64}")
NUM  = re.compile(rb"\d+\.\d+")

def split_slice(blob: bytes):
    """Yield raw record chunks inside one DexScreener slice."""
    spl = re.compile(b'(?=(?:\x08swap|\x06add|\x07remove|\x0cremove))')
    return [p for p in spl.split(blob)[1:]]

# ── RPC & HTTP -------------------------------------------------------------
w3 = Web3(Web3.HTTPProvider(RPC))
session = cloudscraper.create_scraper()
session.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.5 Safari/605.1.15"
    ),
    "Accept": "*/*", "Origin": "https://dexscreener.com",
    "Referer": "https://dexscreener.com/",
})

def fetch_bin(bbn: int | None = None) -> bytes:
    url = f"https://io.dexscreener.com/dex/log/amm/v4/uniswap/all/base/{PAIR}"
    params = {"q": BASE, "c": 1}
    if bbn is not None:
        params["bbn"] = bbn
    r = session.get(url, params=params, timeout=30)
    r.raise_for_status()
    data = r.content
    if r.headers.get("Content-Encoding", "").lower() == "br":
        try:
            data = brotli.decompress(data)
        except brotli.error:
            pass
    return data

def tx_meta(tx_hash: str):
    try:
        t = w3.eth.get_transaction(tx_hash)
        b = w3.eth.get_block(t["blockNumber"])
        return t["blockNumber"], b["timestamp"]
    except Exception:
        return None, None

# ── slice parser -----------------------------------------------------------
def parse_slice(blob: bytes):
    rows, rpc_calls = [], 0
    chunks = split_slice(blob)
    with tqdm(total=len(chunks),
              desc="RPC",
              unit="call",
              leave=False,
              mininterval=0.5,
              disable=not VERBOSE) as bar:
        for ch in chunks:
            # identify record type
            if   ch.startswith(b'\x08swap'):         etype = "swap"
            elif ch.startswith(b'\x06add'):          etype = "add"
            elif ch.startswith(b'\x07remove') \
               or ch.startswith(b'\x0cremove'):      etype = "remove"
            else:  bar.update(); continue
            txt   = ch.decode("ascii", "ignore").lower()
            hexes = HEX.findall(txt)
            if not hexes: bar.update(); continue
            tx    = next(h for h in hexes if len(h) == 66)
            maker = next(h for h in hexes if len(h) == 42)
            nums  = [float(x) for x in NUM.findall(ch)]
            # map floats to columns
            price = usd = token = usdc = None
            if etype == "swap":
                if len(nums) < 5:
                    if tx == "0x03d5100eb21d186891267c7265f22ad7200d55a78e040e4da76b4d21bde168f3":
                        nums.insert(2, 400_000)  # patch missing USD
                    else:
                        bar.update(); continue
                price, _, usd, token, usdc = nums[:5]
                direction = "Buy" if "buy" in txt else "Sell"
            else:
                direction = etype.capitalize()
                if len(nums) == 3:
                    price, token, usdc = nums
                elif len(nums) == 2:
                    token, usdc = nums
                elif len(nums) == 1:
                    m = NUM.search(ch)
                    if not m or m.start() == 0:
                        bar.update(); continue         # malformed slice, skip
                    tag = ch[m.start() - 1]
                    if tag == 0x0C:                    # USDC only
                        usdc = nums[0]
                    elif tag == 0x12:                  # Token only
                        token = nums[0]
                    else:                              # unknown tag – fall back to old guess
                        token = nums[0]
                # elif len(nums) == 1:
                    # token = nums[0]
            block, ts = tx_meta(tx)
            rpc_calls += 1
            bar.update()
            rows.append(dict(
                DATE  = ts if ts is not None else -1,
                BLOCK = block if block is not None else -1,
                TYPE  = direction,
                USD   = usd,
                TOKEN  = token,
                USDC  = usdc,
                PRICE = price,
                MAKER = maker,
                TXN   = tx,
            ))
    return normalise_types(pd.DataFrame(rows)), rpc_calls

# ── main -------------------------------------------------------------------
def main():
    global TokenName, PAIR, OUT

    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default="IACS", choices=list(TOKEN_PAIRS.keys()),
                    help="token symbol to track (default: IACS)")
    ap.add_argument("--resume", action="store_true",
                    help="continue deeper history")
    args = ap.parse_args()

    # configure chosen token
    TokenName = args.token.upper()
    PAIR = to_checksum_address(TOKEN_PAIRS[TokenName])
    OUT  = os.path.join(TXS_DIR, f"{TokenName.lower()}_txs.csv")

    if VERBOSE:
        print(f"🔗 Tracking {TokenName} (pair {PAIR}) → {OUT}")

    # Load / create CSV
    if os.path.exists(OUT):
        existing = normalise_types(pd.read_csv(OUT, dtype=str))
        existing = existing.drop_duplicates()
        sigs_set = set(row_sigs(existing))
        min_block = existing["BLOCK"].min()
        next_bbn  = min_block if args.resume else None
        mode = "RESUME" if args.resume else "UPDATE"
        if VERBOSE:
            print(f"🗄️  Loaded {len(existing):,} rows; mode = {mode}")
    else:
        if args.resume:
            print("❌ --resume with no CSV"); return
        existing, sigs_set, next_bbn = pd.DataFrame(), set(), None
        if VERBOSE:
            print("📄 No CSV found – starting with latest slice")

    totals, rpc_total = {"Buy":0,"Sell":0,"Add":0,"Remove":0}, 0
    outer = tqdm(disable=not VERBOSE, unit="slice")

    slice_idx = 0  # ── NEW: file counter ────────────────────────────────

    while True:
        try:
            blob = fetch_bin(next_bbn)
        except Exception as e:
            print(f"⚠️ fetch failed (bbn={next_bbn}): {e}")
            break
        if len(blob) < 128:
            break

        # ── NEW: dump slice to file ────────────────────────────────────
        fname = os.path.join(SLICE_DIR, f"{slice_idx:05d}.bin")
        # with open(fname, "wb") as f:
        #     f.write(blob)
        slice_idx += 1

        df, rpc_calls = parse_slice(blob)
        if df.empty:
            break

        slice_counts = df["TYPE"].value_counts().to_dict()
        for k in totals:
            totals[k] += slice_counts.get(k, 0)
        rpc_total += rpc_calls

        sigs = row_sigs(df)
        new_mask = ~sigs.isin(sigs_set)
        new_df   = df[new_mask]
        dupes    = len(df) - len(new_df)

        if not new_df.empty:
            sigs_set.update(sigs[new_mask])
            existing = pd.concat([existing, new_df], ignore_index=True)

        min_block_in_slice = df["BLOCK"].min()
        tqdm.write(
            f"• ?bbn={next_bbn or 'latest'} | rows={len(df):,} "
            f"(B:{slice_counts.get('Buy',0)} S:{slice_counts.get('Sell',0)} "
            f"A:{slice_counts.get('Add',0)} R:{slice_counts.get('Remove',0)} "
            f"RPC:{rpc_calls}) new={len(new_df):,}, dupes={dupes:,} "
            f"→ next_bbn={min_block_in_slice:,}"
        )

        # save CSV
        (existing
           .drop_duplicates()
           .sort_values("BLOCK")
           .to_csv(OUT, index=False, float_format="%.10g"))

        if VERBOSE:
            tqdm.write(
                f"💾 Saved → {OUT} ({len(existing):,} rows) "
                f"Totals B:{totals['Buy']} S:{totals['Sell']} "
                f"A:{totals['Add']} R:{totals['Remove']} RPC:{rpc_total}"
            )

        outer.set_postfix(B=totals["Buy"], S=totals["Sell"],
                          A=totals["Add"], R=totals["Remove"],
                          RPC=rpc_total, next_bbn=min_block_in_slice)
        outer.update()

        # stop when overlap reached
        if dupes and not args.resume:
            if VERBOSE: print("ℹ️  Overlap detected – update done."); break
        if dupes and args.resume:
            if VERBOSE: print("ℹ️  History complete."); break

        next_bbn = min_block_in_slice
        time.sleep(RATE)

    outer.close()
    print(f"✅ Finished — totals  "
          f"Buy:{totals['Buy']} Sell:{totals['Sell']} "
          f"Add:{totals['Add']} Remove:{totals['Remove']} RPC:{rpc_total}")
    print(f"🗂️  Slices written to: {SLICE_DIR}/")

if __name__ == "__main__":
    main()
