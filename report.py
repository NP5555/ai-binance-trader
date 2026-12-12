"""
Simple performance report from trade_journal.csv.

Usage:
  python3 report.py
"""
import csv
import os
from collections import defaultdict

JOURNAL = "trade_journal.csv"


def to_float(v, default=0.0):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:
        return default


def main() -> int:
    if not os.path.exists(JOURNAL):
        print("No trade_journal.csv found yet. Run the bot/scanner first.")
        return 1

    rows = []
    with open(JOURNAL, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(row)

    if not rows:
        print("Journal is empty.")
        return 0

    counts = defaultdict(int)
    realized = 0.0
    sell_pnls = []
    for r in rows:
        action = (r.get("action") or "").upper()
        counts[action] += 1
        reason = r.get("reason") or ""
        if action.startswith("SELL_") and "realized_pnl_usdt=" in reason:
            try:
                pnl = float(reason.split("realized_pnl_usdt=")[-1].strip())
                realized += pnl
                sell_pnls.append(pnl)
            except Exception:
                pass

    wins = sum(1 for p in sell_pnls if p > 0)
    losses = sum(1 for p in sell_pnls if p < 0)
    total_sells = len(sell_pnls)

    print("=" * 60)
    print("TRADE JOURNAL REPORT")
    print("=" * 60)
    print(f"Rows: {len(rows)}")
    for k in sorted(counts.keys()):
        print(f"{k:>20}: {counts[k]}")
    print("-" * 60)
    print(f"Sell trades (with PnL): {total_sells}")
    print(f"Wins: {wins}")
    print(f"Losses: {losses}")
    print(f"Win rate: {(wins/total_sells*100):.2f}%" if total_sells else "Win rate: N/A")
    print(f"Realized PnL (USDT): {realized:.4f}")
    if sell_pnls:
        print(f"Avg PnL/trade (USDT): {sum(sell_pnls)/len(sell_pnls):.4f}")
        print(f"Best trade (USDT): {max(sell_pnls):.4f}")
        print(f"Worst trade (USDT): {min(sell_pnls):.4f}")
    print("=" * 60)
    print("Note: This is based on journaled bot actions. Verify against Binance account history.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
