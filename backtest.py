"""
Simple Binance Spot backtest (no orders, no API keys needed for public klines).

Simulates the bot's signal+DCA logic with exits and fees/slippage.
This is an approximation, not a guarantee of live results.

Examples:
  python3 backtest.py --symbol BTCUSDT --interval 1h --days 30
  python3 backtest.py --symbol BTCUSDT --interval 15m --days 14 --strategy signal
"""
import argparse
from dataclasses import dataclass

from binance_client import BinanceClient
from config import load_config
from scanner import _analyze_single


@dataclass
class Trade:
    entry_time: int
    exit_time: int
    entry_price: float
    exit_price: float
    qty: float
    pnl_usdt: float
    pnl_pct: float
    reason: str


def fetch_candles(client: BinanceClient, symbol: str, interval: str, total: int) -> list[dict]:
    # Binance limit per request is 1000; we fetch in chunks backward by endTime.
    all_candles: list[dict] = []
    end_time = None
    while len(all_candles) < total:
        batch_limit = min(1000, total - len(all_candles))
        params = {"symbol": symbol, "interval": interval, "limit": batch_limit}
        if end_time is not None:
            params["endTime"] = end_time
        raw = client._request("GET", "/api/v3/klines", params)
        if not raw:
            break
        batch = []
        for k in raw:
            batch.append({
                "open_time": int(k[0]), "open": float(k[1]), "high": float(k[2]), "low": float(k[3]),
                "close": float(k[4]), "volume": float(k[5]), "close_time": int(k[6]),
            })
        all_candles = batch + all_candles
        end_time = batch[0]["open_time"] - 1
        if len(batch) < batch_limit:
            break
    return all_candles[-total:]


def run_backtest(candles: list[dict], *, symbol: str, strategy: str, buy_amount_usdt: float,
                 stop_loss_pct: float, take_profit_pct: float, trailing_stop_pct: float,
                 fee_pct: float, slippage_pct: float, confirm_interval_candles: list[dict] | None = None,
                 interval: str = "1h") -> dict:
    position = None
    trades: list[Trade] = []
    equity = 0.0  # realized pnl only (USDT)
    peak_equity = 0.0
    max_drawdown = 0.0
    wins = 0
    losses = 0

    # need enough history for indicators
    start = 60
    for i in range(start, len(candles)):
        window = candles[: i + 1]
        c = candles[i]
        price = c["close"]
        high = c["high"]
        low = c["low"]

        if position:
            entry = position["entry_price"]
            peak = position["peak_price"]
            # update peak with candle high (optimistic but reasonable)
            if high > peak:
                peak = high
                position["peak_price"] = peak

            exit_reason = None
            exit_price = None
            # check SL first (conservative)
            if stop_loss_pct > 0 and low <= entry * (1 - stop_loss_pct / 100.0):
                exit_reason = "STOP_LOSS"
                exit_price = entry * (1 - stop_loss_pct / 100.0)
            # TP
            tp_price = entry * (1 + take_profit_pct / 100.0) if take_profit_pct > 0 else None
            if exit_price is None and tp_price is not None and high >= tp_price:
                exit_reason = "TAKE_PROFIT"
                exit_price = tp_price
            # trailing
            if exit_price is None and trailing_stop_pct > 0 and peak > entry:
                trail_trigger = peak * (1 - trailing_stop_pct / 100.0)
                if low <= trail_trigger:
                    exit_reason = "TRAILING_STOP"
                    exit_price = trail_trigger

            if exit_reason and exit_price is not None:
                # apply slippage/fees on exit
                exit_fill = exit_price * (1 - slippage_pct / 100.0)
                gross = (exit_fill - position["entry_fill"]) * position["qty"]
                fees = (position["entry_fill"] * position["qty"] + exit_fill * position["qty"]) * (fee_pct / 100.0)
                pnl = gross - fees
                pnl_pct = (pnl / (position["entry_fill"] * position["qty"])) * 100.0
                trades.append(Trade(position["entry_time"], c["close_time"], position["entry_price"], exit_fill, position["qty"], pnl, pnl_pct, exit_reason))
                equity += pnl
                peak_equity = max(peak_equity, equity)
                max_drawdown = max(max_drawdown, peak_equity - equity)
                if pnl >= 0:
                    wins += 1
                else:
                    losses += 1
                position = None
            continue

        # No position: entry?
        should_buy = False
        reason = ""
        if strategy == "signal":
            base = _analyze_single(symbol, interval, window[-120:])
            should_buy = base["signal"] == "BUY"
            reason = f"signal score={base['score']} rsi={base['rsi_14']}"
            # optional simple confirmation using same timeframe trend proxy: require score >=4
            if should_buy and base["score"] < 4:
                should_buy = False
                reason += " (blocked: low score)"
        else:
            # simple DCA: buy every N candles approximation (every 24 candles for 1h ~ daily)
            # For backtest simplicity: buy when no position and every 24 bars.
            if i % 24 == 0:
                should_buy = True
                reason = "DCA interval buy"

        if should_buy:
            entry_fill = price * (1 + slippage_pct / 100.0)
            fee = buy_amount_usdt * (fee_pct / 100.0)
            effective_usdt = buy_amount_usdt - fee
            qty = effective_usdt / entry_fill if entry_fill > 0 else 0
            position = {
                "entry_time": c["close_time"],
                "entry_price": price,
                "entry_fill": entry_fill,
                "qty": qty,
                "peak_price": price,
            }

    # close open position at end
    if position:
        c = candles[-1]
        exit_fill = c["close"] * (1 - slippage_pct / 100.0)
        gross = (exit_fill - position["entry_fill"]) * position["qty"]
        fees = (position["entry_fill"] * position["qty"] + exit_fill * position["qty"]) * (fee_pct / 100.0)
        pnl = gross - fees
        pnl_pct = (pnl / (position["entry_fill"] * position["qty"])) * 100.0
        trades.append(Trade(position["entry_time"], c["close_time"], position["entry_price"], exit_fill, position["qty"], pnl, pnl_pct, "END_OF_TEST"))
        equity += pnl
        peak_equity = max(peak_equity, equity)
        max_drawdown = max(max_drawdown, peak_equity - equity)
        if pnl >= 0:
            wins += 1
        else:
            losses += 1

    total = wins + losses
    win_rate = (wins / total * 100.0) if total else 0.0
    gross_profit = sum(t.pnl_usdt for t in trades if t.pnl_usdt > 0)
    gross_loss = abs(sum(t.pnl_usdt for t in trades if t.pnl_usdt < 0))
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (float('inf') if gross_profit > 0 else 0.0)
    avg_pnl = (equity / total) if total else 0.0

    return {
        "symbol": symbol,
        "interval": interval,
        "strategy": strategy,
        "candles": len(candles),
        "trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": round(win_rate, 2),
        "net_pnl_usdt": round(equity, 4),
        "avg_pnl_usdt": round(avg_pnl, 4),
        "gross_profit_usdt": round(gross_profit, 4),
        "gross_loss_usdt": round(gross_loss, 4),
        "profit_factor": round(profit_factor, 4) if profit_factor != float('inf') else "inf",
        "max_drawdown_usdt": round(max_drawdown, 4),
        "fee_pct_per_side": fee_pct,
        "slippage_pct_per_side": slippage_pct,
        "note": "Approximation only. Past/backtested performance does not guarantee future profit.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default=None)
    parser.add_argument("--interval", default=None)
    parser.add_argument("--days", type=int, default=30, help="Approx days of history (used to estimate candle count)")
    parser.add_argument("--strategy", default=None, choices=["dca", "signal"])
    parser.add_argument("--buy-amount", type=float, default=None)
    parser.add_argument("--stop-loss-pct", type=float, default=None)
    parser.add_argument("--take-profit-pct", type=float, default=None)
    parser.add_argument("--trailing-stop-pct", type=float, default=None)
    parser.add_argument("--fee-pct", type=float, default=None)
    parser.add_argument("--slippage-pct", type=float, default=None)
    args = parser.parse_args()

    cfg = load_config()
    symbol = (args.symbol or cfg.symbol).upper()
    interval = args.interval or cfg.signal_interval
    strategy = args.strategy or cfg.strategy_mode
    buy_amount = args.buy_amount if args.buy_amount is not None else cfg.buy_amount_usdt
    sl = args.stop_loss_pct if args.stop_loss_pct is not None else cfg.stop_loss_pct
    tp = args.take_profit_pct if args.take_profit_pct is not None else cfg.take_profit_pct
    trail = args.trailing_stop_pct if args.trailing_stop_pct is not None else cfg.trailing_stop_pct
    fee = args.fee_pct if args.fee_pct is not None else cfg.fee_pct
    slip = args.slippage_pct if args.slippage_pct is not None else cfg.slippage_pct

    # rough candle count
    per_day = {"1m": 1440, "5m": 288, "15m": 96, "1h": 24, "4h": 6, "1d": 1}
    candles_per_day = per_day.get(interval, 24)
    total = min(1000, max(120, args.days * candles_per_day))

    client = BinanceClient(cfg.api_key or "public", cfg.api_secret or "public", cfg.base_url)
    print(f"Fetching {total} {interval} candles for {symbol}...")
    candles = fetch_candles(client, symbol, interval, total)
    if len(candles) < 80:
        raise SystemExit(f"Not enough candles fetched ({len(candles)}).")

    result = run_backtest(
        candles,
        symbol=symbol,
        strategy=strategy,
        buy_amount_usdt=buy_amount,
        stop_loss_pct=sl,
        take_profit_pct=tp,
        trailing_stop_pct=trail,
        fee_pct=fee,
        slippage_pct=slip,
        interval=interval,
    )

    print("=" * 72)
    print("BINANCE SPOT BACKTEST (approximate)")
    print("=" * 72)
    for k, v in result.items():
        print(f"{k:>22}: {v}")
    print("=" * 72)
    print("Interpretation tips:")
    print("- Net PnL must be after fees/slippage (included).")
    print("- A positive result here does NOT guarantee future profit.")
    print("- Test multiple periods/market conditions before trusting a strategy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
