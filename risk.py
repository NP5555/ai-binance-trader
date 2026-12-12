import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone


STATE_FILE = "state.json"


@dataclass
class RiskDecision:
    ok: bool
    reason: str


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def default_state() -> dict:
    return {
        "date": _today_utc(),
        "spent_today_usdt": 0.0,
        "realized_pnl_today_usdt": 0.0,
        "last_buy_price": None,
        "last_buy_at": None,
        "position": None,  # {symbol, qty, entry_price, entry_time, peak_price, stop_loss_pct, take_profit_pct, trailing_stop_pct}
    }


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return default_state()
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    # Ensure keys exist (backward compatible)
    base = default_state()
    for k, v in base.items():
        state.setdefault(k, v)
    # Reset daily counters when day changes (UTC)
    if state.get("date") != _today_utc():
        state["date"] = _today_utc()
        state["spent_today_usdt"] = 0.0
        state["realized_pnl_today_usdt"] = 0.0
    return state


def save_state(state: dict) -> None:
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, STATE_FILE)


def record_buy(state: dict, *, symbol: str, amount_usdt: float, price: float, qty: float,
               stop_loss_pct: float, take_profit_pct: float, trailing_stop_pct: float) -> dict:
    state["date"] = _today_utc()
    state["spent_today_usdt"] = float(state.get("spent_today_usdt", 0.0)) + float(amount_usdt)
    state["last_buy_price"] = float(price)
    state["last_buy_at"] = datetime.now(timezone.utc).isoformat()
    state["position"] = {
        "symbol": symbol,
        "qty": float(qty),
        "entry_price": float(price),
        "entry_time": datetime.now(timezone.utc).isoformat(),
        "peak_price": float(price),
        "stop_loss_pct": float(stop_loss_pct),
        "take_profit_pct": float(take_profit_pct),
        "trailing_stop_pct": float(trailing_stop_pct),
    }
    return state


def clear_position(state: dict, realized_pnl_usdt: float = 0.0) -> dict:
    state["position"] = None
    state["realized_pnl_today_usdt"] = float(state.get("realized_pnl_today_usdt", 0.0)) + float(realized_pnl_usdt)
    return state


def check_risk(
    *,
    buy_amount_usdt: float,
    max_order_usdt: float,
    max_daily_spend_usdt: float,
    min_usdt_reserve: float,
    quote_free_balance: float,
    spent_today_usdt: float,
) -> RiskDecision:
    if buy_amount_usdt <= 0:
        return RiskDecision(False, "Buy amount must be > 0.")
    if buy_amount_usdt > max_order_usdt:
        return RiskDecision(False, f"Buy amount {buy_amount_usdt} exceeds MAX_ORDER_USDT {max_order_usdt}.")
    if spent_today_usdt + buy_amount_usdt > max_daily_spend_usdt:
        return RiskDecision(
            False,
            f"Daily spend limit reached: spent_today={spent_today_usdt:.2f} + buy={buy_amount_usdt:.2f} > MAX_DAILY_SPEND_USDT={max_daily_spend_usdt:.2f}.",
        )
    available_after_reserve = quote_free_balance - min_usdt_reserve
    if available_after_reserve < buy_amount_usdt:
        return RiskDecision(
            False,
            f"Insufficient free balance after reserve: free={quote_free_balance:.2f}, reserve={min_usdt_reserve:.2f}, needed={buy_amount_usdt:.2f}.",
        )
    return RiskDecision(True, "Risk checks passed.")


@dataclass
class ExitDecision:
    should_exit: bool
    reason: str
    exit_type: str  # STOP_LOSS | TAKE_PROFIT | TRAILING_STOP | NONE


def check_exit(position: dict, current_price: float) -> ExitDecision:
    if not position:
        return ExitDecision(False, "No open position.", "NONE")
    entry = float(position["entry_price"])
    qty = float(position.get("qty", 0))
    if entry <= 0 or qty <= 0:
        return ExitDecision(False, "Invalid position state.", "NONE")

    stop_loss_pct = float(position.get("stop_loss_pct", 0) or 0)
    take_profit_pct = float(position.get("take_profit_pct", 0) or 0)
    trailing_stop_pct = float(position.get("trailing_stop_pct", 0) or 0)
    peak = float(position.get("peak_price", entry) or entry)

    # Update peak for trailing logic (caller should persist)
    if current_price > peak:
        peak = current_price

    pnl_pct = ((current_price - entry) / entry) * 100.0

    if stop_loss_pct > 0 and current_price <= entry * (1 - stop_loss_pct / 100.0):
        return ExitDecision(True, f"Stop-loss hit: price {current_price:.4f} <= {entry * (1 - stop_loss_pct / 100.0):.4f} ({pnl_pct:.2f}% from entry).", "STOP_LOSS")

    if take_profit_pct > 0 and current_price >= entry * (1 + take_profit_pct / 100.0):
        return ExitDecision(True, f"Take-profit hit: price {current_price:.4f} >= {entry * (1 + take_profit_pct / 100.0):.4f} ({pnl_pct:.2f}% from entry).", "TAKE_PROFIT")

    if trailing_stop_pct > 0 and peak > entry:
        trail_trigger = peak * (1 - trailing_stop_pct / 100.0)
        if current_price <= trail_trigger:
            return ExitDecision(True, f"Trailing stop hit: price {current_price:.4f} <= {trail_trigger:.4f} (peak {peak:.4f}, trail {trailing_stop_pct:.2f}%, pnl {pnl_pct:.2f}%).", "TRAILING_STOP")

    return ExitDecision(False, f"Hold position: pnl {pnl_pct:.2f}% (entry {entry:.4f}, price {current_price:.4f}, peak {peak:.4f}).", "NONE")
