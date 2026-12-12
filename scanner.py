"""
Binance Spot signal scanner (public market data, no orders).

Features:
- RSI(14), EMA(20/50), volume context
- Optional multi-timeframe confirmation (e.g. 1h + 15m)
- Conservative BUY/WAIT proposal with reasons

Examples:
  python3 scanner.py --symbol BTCUSDT --interval 1h
  python3 scanner.py --symbol BTCUSDT --interval 1h --confirm-interval 15m
  python3 scanner.py --symbol ETHUSDT --interval 15m --json
"""
import argparse
import json
from dataclasses import asdict, dataclass
from typing import Any

from binance_client import BinanceClient
from config import load_config


def ema(values: list[float], period: int) -> list[float | None]:
    if period <= 0 or len(values) < period:
        return [None] * len(values)
    out: list[float | None] = [None] * (period - 1)
    seed = sum(values[:period]) / period
    out.append(seed)
    k = 2 / (period + 1)
    prev = seed
    for v in values[period:]:
        prev = (v - prev) * k + prev
        out.append(prev)
    return out


def rsi(values: list[float], period: int = 14) -> list[float | None]:
    if len(values) < period + 1:
        return [None] * len(values)
    out: list[float | None] = [None] * len(values)
    gains = []
    losses = []
    for i in range(1, period + 1):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    def calc_rs(avg_g: float, avg_l: float) -> float:
        if avg_l == 0:
            return 100.0
        rs = avg_g / avg_l
        return 100 - (100 / (1 + rs))

    out[period] = calc_rs(avg_gain, avg_loss)
    for i in range(period + 1, len(values)):
        change = values[i] - values[i - 1]
        gain = max(change, 0.0)
        loss = max(-change, 0.0)
        avg_gain = ((avg_gain * (period - 1)) + gain) / period
        avg_loss = ((avg_loss * (period - 1)) + loss) / period
        out[i] = calc_rs(avg_gain, avg_loss)
    return out


@dataclass
class ScanResult:
    symbol: str
    interval: str
    price: float
    rsi_14: float | None
    ema_20: float | None
    ema_50: float | None
    trend: str
    volume_last: float
    volume_avg_20: float | None
    signal: str  # BUY or WAIT
    confidence: str  # LOW/MEDIUM/HIGH/N/A
    score: int
    reasons: list[str]
    risk_note: str
    confirm_interval: str | None = None
    confirm_signal: str | None = None
    confirm_reasons: list[str] | None = None


def _analyze_single(symbol: str, interval: str, candles: list[dict]) -> dict[str, Any]:
    closes = [c["close"] for c in candles]
    volumes = [c["volume"] for c in candles]
    price = closes[-1]
    ema20_series = ema(closes, 20)
    ema50_series = ema(closes, 50)
    rsi_series = rsi(closes, 14)
    ema20 = ema20_series[-1]
    ema50 = ema50_series[-1]
    rsi14 = rsi_series[-1]
    vol_last = volumes[-1]
    vol_avg_20 = sum(volumes[-20:]) / 20 if len(volumes) >= 20 else None

    reasons: list[str] = []
    score = 0
    buy = False

    if ema20 is not None and ema50 is not None:
        uptrend = ema20 >= ema50
        trend = "BULLISH (EMA20 >= EMA50)" if uptrend else "BEARISH/NEUTRAL (EMA20 < EMA50)"
        reasons.append(f"Trend: {trend}.")
        if uptrend:
            score += 2
    else:
        uptrend = False
        trend = "UNKNOWN (not enough data)"
        reasons.append("Not enough candles for EMA trend.")

    if rsi14 is not None:
        reasons.append(f"RSI(14)={rsi14:.2f}.")
        if rsi14 < 30:
            reasons.append("RSI oversold (<30).")
            score += 1
        elif rsi14 > 70:
            reasons.append("RSI overbought (>70).")
            score -= 2
        elif 35 <= rsi14 <= 55:
            reasons.append("RSI in pullback/buy zone (35-55).")
            score += 1
    else:
        reasons.append("Not enough candles for RSI.")

    if ema20 is not None:
        above_ema20 = price >= ema20 * 0.995
        reasons.append(f"Price {'near/above' if above_ema20 else 'below'} EMA20 ({price:.4f} vs {ema20:.4f}).")
        if above_ema20:
            score += 1
    if ema50 is not None:
        above_ema50 = price >= ema50 * 0.98
        reasons.append(f"Price {'above' if price >= ema50 else 'below'} EMA50 ({price:.4f} vs {ema50:.4f}).")
        if above_ema50:
            score += 1

    if vol_avg_20 is not None and vol_avg_20 > 0:
        vol_ratio = vol_last / vol_avg_20
        reasons.append(f"Volume ratio vs avg20: {vol_ratio:.2f}x.")
        if vol_ratio >= 0.8:
            score += 1

    # Conservative rules
    if ema20 is not None and ema50 is not None and rsi14 is not None:
        overbought = rsi14 >= 70
        pullback_zone = 35 <= rsi14 <= 55 and price >= ema20 * 0.995
        oversold_bounce = rsi14 <= 30 and price >= ema50 * 0.98
        strong_uptrend = uptrend and price >= ema50
        if overbought:
            buy = False
            reasons.append("Rule: no buy while overbought.")
        elif strong_uptrend and pullback_zone:
            buy = True
            reasons.append("Rule matched: uptrend + RSI pullback zone near/above EMA20.")
        elif strong_uptrend and oversold_bounce:
            buy = True
            reasons.append("Rule matched: uptrend context + oversold bounce area.")
        else:
            reasons.append("No conservative buy rule matched.")
    else:
        reasons.append("Insufficient indicator data.")

    confidence = "N/A"
    if buy:
        if score >= 5:
            confidence = "HIGH"
        elif score >= 4:
            confidence = "MEDIUM"
        else:
            confidence = "LOW"

    return {
        "symbol": symbol,
        "interval": interval,
        "price": price,
        "rsi_14": round(rsi14, 4) if rsi14 is not None else None,
        "ema_20": round(ema20, 6) if ema20 is not None else None,
        "ema_50": round(ema50, 6) if ema50 is not None else None,
        "trend": trend,
        "volume_last": vol_last,
        "volume_avg_20": round(vol_avg_20, 6) if vol_avg_20 is not None else None,
        "signal": "BUY" if buy else "WAIT",
        "confidence": confidence,
        "score": score,
        "reasons": reasons,
    }


def analyze(symbol: str, interval: str, candles: list[dict]) -> ScanResult:
    base = _analyze_single(symbol, interval, candles)
    return ScanResult(**base, risk_note="Signal is informational only, not financial advice and not a profit guarantee. Validate with risk gateway and use DRY_RUN first.")


def scan_with_confirmation(client: BinanceClient, symbol: str, interval: str, confirm_interval: str | None = None, limit: int = 120) -> ScanResult:
    candles = client.klines(symbol=symbol, interval=interval, limit=limit)
    if len(candles) < 60:
        raise RuntimeError(f"Not enough candle data for {symbol} {interval} ({len(candles)}).")
    base = _analyze_single(symbol, interval, candles)

    confirm_reasons = None
    confirm_signal = None
    final_signal = base["signal"]
    final_confidence = base["confidence"]
    final_reasons = list(base["reasons"])

    if confirm_interval:
        confirm_candles = client.klines(symbol=symbol, interval=confirm_interval, limit=limit)
        if len(confirm_candles) < 60:
            raise RuntimeError(f"Not enough candle data for {symbol} {confirm_interval} ({len(confirm_candles)}).")
        confirm = _analyze_single(symbol, confirm_interval, confirm_candles)
        confirm_signal = confirm["signal"]
        confirm_reasons = confirm["reasons"]
        final_reasons.append(f"Confirmation ({confirm_interval}): {confirm_signal} (score {confirm['score']}, RSI {confirm['rsi_14']}, trend {confirm['trend']}).")
        if base["signal"] == "BUY" and confirm_signal != "BUY":
            final_signal = "WAIT"
            final_confidence = "N/A"
            final_reasons.append("Final decision: WAIT because confirmation interval did not agree.")
        elif base["signal"] == "BUY" and confirm_signal == "BUY":
            final_reasons.append("Final decision: BUY confirmed by both timeframes.")
            if base["score"] >= 5 and confirm["score"] >= 4:
                final_confidence = "HIGH"
            else:
                final_confidence = "MEDIUM"

    return ScanResult(
        symbol=base["symbol"],
        interval=base["interval"],
        price=base["price"],
        rsi_14=base["rsi_14"],
        ema_20=base["ema_20"],
        ema_50=base["ema_50"],
        trend=base["trend"],
        volume_last=base["volume_last"],
        volume_avg_20=base["volume_avg_20"],
        signal=final_signal,
        confidence=final_confidence,
        score=base["score"],
        reasons=final_reasons,
        confirm_interval=confirm_interval,
        confirm_signal=confirm_signal,
        confirm_reasons=confirm_reasons,
        risk_note="Signal is informational only, not financial advice and not a profit guarantee. Validate with risk gateway and use DRY_RUN first.",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default=None, help="Spot symbol, e.g. BTCUSDT")
    parser.add_argument("--interval", default=None, help="Primary interval (default from .env SIGNAL_INTERVAL)")
    parser.add_argument("--confirm-interval", default=None, help="Confirmation interval (e.g. 15m). Use 'none' to disable.")
    parser.add_argument("--limit", type=int, default=120)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    cfg = load_config()
    symbol = (args.symbol or cfg.symbol).upper()
    interval = args.interval or cfg.signal_interval
    confirm_interval = args.confirm_interval
    if confirm_interval is None:
        confirm_interval = cfg.confirm_interval if cfg.use_confirmation else None
    if isinstance(confirm_interval, str) and confirm_interval.lower() in {"none", "off", "false", "0"}:
        confirm_interval = None

    client = BinanceClient(cfg.api_key or "public", cfg.api_secret or "public", cfg.base_url)
    result = scan_with_confirmation(client, symbol, interval, confirm_interval, limit=args.limit)

    if args.json:
        print(json.dumps(asdict(result), indent=2))
        return 0

    print("=" * 72)
    print("BINANCE SPOT SCANNER (public data)")
    print("=" * 72)
    print(f"Symbol:     {result.symbol}")
    print(f"Interval:   {result.interval}")
    if result.confirm_interval:
        print(f"Confirm:    {result.confirm_interval} -> {result.confirm_signal}")
    print(f"Price:      {result.price}")
    print(f"RSI(14):    {result.rsi_14}")
    print(f"EMA(20):    {result.ema_20}")
    print(f"EMA(50):    {result.ema_50}")
    print(f"Trend:      {result.trend}")
    print(f"Volume:     last={result.volume_last} avg20={result.volume_avg_20}")
    print(f"Score:      {result.score}")
    print("-" * 72)
    print(f"SIGNAL:     {result.signal}  (confidence: {result.confidence})")
    print("Reasons:")
    for r in result.reasons:
        print(f" - {r}")
    print("-" * 72)
    print(f"Risk note:  {result.risk_note}")
    if result.signal == "BUY":
        print()
        print("Next safe step (no order placed):")
        print(f"  python3 propose_trade.py --symbol {result.symbol} --side BUY --amount-usdt {cfg.buy_amount_usdt} --reason \"scanner {result.interval} confirmed\"")
        print("Then run bot in DRY_RUN mode before any real trading.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
