import csv
import os
import signal
import time
from datetime import datetime, timezone

from binance_client import BinanceAPIError, BinanceClient
from config import load_config, validate_config
from risk import check_exit, check_risk, clear_position, load_state, record_buy, save_state
from scanner import scan_with_confirmation
from strategy_dca import decide_dca


JOURNAL_FILE = "trade_journal.csv"
JOURNAL_FIELDS = [
    "timestamp_utc",
    "mode",
    "symbol",
    "price",
    "action",
    "quote_amount_usdt",
    "quantity_base",
    "order_id",
    "status",
    "reason",
]


running = True


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def log(msg: str) -> None:
    print(f"[{_now()}] {msg}", flush=True)


def handle_stop(signum, frame):
    global running
    running = False
    log(f"Received signal {signum}. Stopping after current step...")


def ensure_journal() -> None:
    if os.path.exists(JOURNAL_FILE):
        return
    with open(JOURNAL_FILE, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS)
        writer.writeheader()


def journal(row: dict) -> None:
    ensure_journal()
    with open(JOURNAL_FILE, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS)
        writer.writerow({k: row.get(k, "") for k in JOURNAL_FIELDS})


def _iso_utc(ts=None):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc) if ts is not None else datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _parse_utc(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def make_proposal(cfg, side: str, price: float, reason: str, qty: float = 0.0, quote_amount_usdt: float = 0.0) -> dict:
    now = datetime.now(timezone.utc)
    exp = now.timestamp() + (cfg.proposal_expires_minutes * 60)
    return {
        "id": f"PROP-{int(now.timestamp())}-{side}",
        "created_at_utc": _iso_utc(now.timestamp()),
        "expires_at_utc": _iso_utc(exp),
        "status": "PENDING",
        "side": side,
        "symbol": cfg.symbol,
        "price": price,
        "quote_amount_usdt": float(quote_amount_usdt),
        "qty": float(qty),
        "reason": reason,
        "stop_loss_pct": cfg.stop_loss_pct,
        "take_profit_pct": cfg.take_profit_pct,
        "trailing_stop_pct": cfg.trailing_stop_pct,
    }


def proposal_is_expired(proposal: dict) -> bool:
    exp = _parse_utc(proposal.get("expires_at_utc", ""))
    return bool(exp and datetime.now(timezone.utc) >= exp)


def get_pending_proposal(state: dict):
    p = state.get("pending_proposal")
    if not p or not isinstance(p, dict):
        return None
    if p.get("status") in {"PENDING", "APPROVED"}:
        return p
    return None


def set_pending_proposal(state: dict, proposal: dict | None) -> dict:
    state["pending_proposal"] = proposal
    return state


def print_banner(cfg) -> None:
    mode = "DRY-RUN (NO REAL ORDERS)" if cfg.dry_run else "LIVE TRADING (REAL ORDERS)"
    env = "TESTNET" if cfg.use_testnet else "PRODUCTION"
    print("=" * 72)
    print("AI Binance Trader Bot (Spot) - safe starter")
    print("=" * 72)
    print(f"Mode:      {mode}")
    print(f"Env:       {env} ({cfg.base_url})")
    print(f"Symbol:    {cfg.symbol}")
    print(f"Strategy:  {cfg.strategy_mode}")
    print(f"Buy size:  {cfg.buy_amount_usdt} {cfg.quote_asset} per buy")
    print(f"Interval:  {cfg.interval_seconds} seconds")
    if cfg.strategy_mode == "dca":
        print(f"DCA drop:  {cfg.drop_pct_to_buy}% (0 = buy every interval)")
    else:
        print(f"Signal:    {cfg.signal_interval} with confirmation={cfg.confirm_interval if cfg.use_confirmation else 'off'}")
    print(f"Exits:     SL={cfg.stop_loss_pct}% TP={cfg.take_profit_pct}% TRAIL={cfg.trailing_stop_pct}%")
    print(f"Limits:    max_order={cfg.max_order_usdt} {cfg.quote_asset}, max_daily={cfg.max_daily_spend_usdt} {cfg.quote_asset}, reserve={cfg.min_usdt_reserve} {cfg.quote_asset}")
    print(f"Approval:  {'ON (dashboard approval required)' if cfg.approval_mode else 'OFF (auto-executes when rules pass)'} | expires={cfg.proposal_expires_minutes}m")
    print("Safety:    Spot-only | No withdrawals | Risk checks before every order")
    print("=" * 72)
    if not cfg.dry_run:
        print("WARNING: DRY_RUN is OFF. Real orders may be placed if permissions allow.")
        print("WARNING: Keep withdrawals DISABLED on your Binance API key.")
    else:
        print("DRY_RUN is ON. The bot will simulate buys/sells and write to the journal.")
    print()


def fetch_quote_balance(client: BinanceClient, quote_asset: str) -> float:
    bal = client.get_asset_balance(quote_asset)
    return float(bal.get("free", 0.0))


def place_or_simulate_buy(client: BinanceClient, cfg, price: float) -> dict:
    if cfg.dry_run:
        qty = cfg.buy_amount_usdt / price if price > 0 else 0.0
        return {
            "orderId": f"DRYRUN-BUY-{int(time.time())}",
            "status": "SIMULATED",
            "executedQty": f"{qty:.8f}",
            "cummulativeQuoteQty": f"{cfg.buy_amount_usdt:.2f}",
        }
    return client.create_market_buy_quote(cfg.symbol, cfg.buy_amount_usdt)


def place_or_simulate_sell(client: BinanceClient, cfg, qty: float, price: float) -> dict:
    if cfg.dry_run:
        quote = qty * price
        return {
            "orderId": f"DRYRUN-SELL-{int(time.time())}",
            "status": "SIMULATED",
            "executedQty": f"{qty:.8f}",
            "cummulativeQuoteQty": f"{quote:.2f}",
        }
    # For live, quantity precision should match symbol rules. We use a safe default.
    return client.create_market_sell_qty(cfg.symbol, qty, quantity_precision=6)


def get_signal_decision(client: BinanceClient, cfg) -> tuple[bool, str]:
    confirm_interval = cfg.confirm_interval if cfg.use_confirmation else None
    result = scan_with_confirmation(client, cfg.symbol, cfg.signal_interval, confirm_interval)
    reason = f"signal={result.signal} confidence={result.confidence} score={result.score} rsi={result.rsi_14} trend={result.trend}"
    # include top reason
    if result.reasons:
        reason += f" | {result.reasons[-1]}"
    return (result.signal == "BUY"), reason


def main() -> int:
    cfg = load_config()
    errors = validate_config(cfg)
    if errors:
        print("Configuration errors:")
        for e in errors:
            print(f" - {e}")
        print("\nCopy .env.example to .env and fill in your values.")
        return 1

    print_banner(cfg)
    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)

    client = BinanceClient(cfg.api_key, cfg.api_secret, cfg.base_url)
    ensure_journal()

    log("Connecting to Binance...")
    try:
        client.ping()
        server_time = client.server_time()
        local_time = int(time.time() * 1000)
        log(f"Connected. Server time drift: {abs(server_time - local_time)} ms")
    except Exception as e:
        log(f"Startup connection failed: {e}")
        return 1

    try:
        price = client.ticker_price(cfg.symbol)
        log(f"Current {cfg.symbol} price: {price}")
        quote_bal = fetch_quote_balance(client, cfg.quote_asset)
        log(f"Free {cfg.quote_asset} balance: {quote_bal}")
        base_asset = cfg.symbol.replace(cfg.quote_asset, "")
        if base_asset:
            base_bal = client.get_asset_balance(base_asset)
            log(f"{base_asset} balance: free={base_bal['free']} locked={base_bal['locked']}")
    except BinanceAPIError as e:
        log(f"Startup read failed (check API key permissions/IP restriction): {e}")
        return 1
    except Exception as e:
        log(f"Startup read failed: {e}")
        return 1

    if not cfg.dry_run:
        log("FINAL SAFETY CHECK: DRY_RUN is OFF. Starting in 10 seconds. Press Ctrl+C to cancel.")
        for i in range(10, 0, -1):
            if not running:
                log("Cancelled before live trading.")
                return 0
            time.sleep(1)
            if i in (10, 5, 3, 2, 1):
                log(f"Starting live mode in {i}s...")

    consecutive_errors = 0
    state = load_state()
    log("Bot started. Press Ctrl+C to stop.")

    while running:
        cycle_started = time.time()
        try:
            state = load_state()
            if state.get("paused"):
                log("Bot paused (dashboard control). Skipping cycle.")
                # still sleep below
                consecutive_errors = 0
                elapsed = time.time() - cycle_started
                sleep_for = max(1, cfg.interval_seconds - int(elapsed))
                for _ in range(sleep_for):
                    if not running:
                        break
                    time.sleep(1)
                continue
            price = client.ticker_price(cfg.symbol)
            quote_bal = fetch_quote_balance(client, cfg.quote_asset)
            pending = get_pending_proposal(state)

            # Handle expired / approved proposals first
            if pending and pending.get("status") == "PENDING" and proposal_is_expired(pending):
                pending["status"] = "EXPIRED"
                state["pending_proposal"] = pending
                save_state(state)
                journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "PROPOSAL_EXPIRED", "quote_amount_usdt": pending.get("quote_amount_usdt", 0), "quantity_base": pending.get("qty", 0), "order_id": pending.get("id",""), "status": "EXPIRED", "reason": pending.get("reason","")})
                log(f"Proposal expired: {pending.get('id')} {pending.get('side')}")
                pending = None

            if pending and pending.get("status") == "APPROVED":
                side = pending.get("side")
                if side == "SELL":
                    position = state.get("position")
                    qty = float((position or {}).get("qty", 0))
                    if not position or position.get("symbol") != cfg.symbol or qty <= 0:
                        pending["status"] = "CANCELLED"
                        pending["note"] = "No open position to sell"
                        state["pending_proposal"] = pending
                        save_state(state)
                        log("Approved SELL proposal cancelled: no open position.")
                    else:
                        entry = float(position.get("entry_price", 0))
                        log(f"Executing APPROVED SELL proposal {pending.get('id')} qty={qty}")
                        result = place_or_simulate_sell(client, cfg, qty, price)
                        order_id = result.get("orderId", "")
                        status = result.get("status", "")
                        executed_qty = float(result.get("executedQty", qty) or qty)
                        cum_quote = float(result.get("cummulativeQuoteQty", executed_qty * price) or (executed_qty * price))
                        realized_pnl = cum_quote - (entry * executed_qty)
                        state = clear_position(state, realized_pnl_usdt=realized_pnl)
                        pending["status"] = "EXECUTED"
                        pending["executed_at_utc"] = _now()
                        pending["execution_price"] = price
                        pending["order_id"] = order_id
                        state["pending_proposal"] = pending
                        save_state(state)
                        journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "SELL_APPROVED", "quote_amount_usdt": f"{cum_quote:.2f}", "quantity_base": f"{executed_qty:.8f}", "order_id": order_id, "status": status, "reason": f"{pending.get('reason','')} | realized_pnl_usdt={realized_pnl:.4f}"})
                        log(f"Approved SELL executed: id={order_id} status={status} pnl_usdt={realized_pnl:.4f}")
                elif side == "BUY":
                    # Re-check risk before executing approved buy
                    if state.get("position"):
                        pending["status"] = "CANCELLED"
                        pending["note"] = "Position already open"
                        state["pending_proposal"] = pending
                        save_state(state)
                        log("Approved BUY proposal cancelled: position already open.")
                    else:
                        risk = check_risk(
                            buy_amount_usdt=cfg.buy_amount_usdt,
                            max_order_usdt=cfg.max_order_usdt,
                            max_daily_spend_usdt=cfg.max_daily_spend_usdt,
                            min_usdt_reserve=cfg.min_usdt_reserve,
                            quote_free_balance=quote_bal,
                            spent_today_usdt=float(state.get("spent_today_usdt", 0.0)),
                        )
                        if not risk.ok:
                            pending["status"] = "CANCELLED"
                            pending["note"] = f"Risk blocked at execution: {risk.reason}"
                            state["pending_proposal"] = pending
                            save_state(state)
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "BUY_BLOCKED", "quote_amount_usdt": cfg.buy_amount_usdt, "quantity_base": 0, "order_id": pending.get('id',''), "status": "BLOCKED", "reason": risk.reason})
                            log(f"Approved BUY blocked by risk: {risk.reason}")
                        else:
                            log(f"Executing APPROVED BUY proposal {pending.get('id')}")
                            result = place_or_simulate_buy(client, cfg, price)
                            order_id = result.get("orderId", "")
                            status = result.get("status", "")
                            executed_qty = float(result.get("executedQty", 0) or (cfg.buy_amount_usdt / price))
                            cum_quote = float(result.get("cummulativeQuoteQty", cfg.buy_amount_usdt) or cfg.buy_amount_usdt)
                            state = record_buy(state, symbol=cfg.symbol, amount_usdt=cum_quote, price=price, qty=executed_qty, stop_loss_pct=cfg.stop_loss_pct, take_profit_pct=cfg.take_profit_pct, trailing_stop_pct=cfg.trailing_stop_pct)
                            pending["status"] = "EXECUTED"
                            pending["executed_at_utc"] = _now()
                            pending["execution_price"] = price
                            pending["order_id"] = order_id
                            state["pending_proposal"] = pending
                            save_state(state)
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "BUY_APPROVED", "quote_amount_usdt": f"{cum_quote:.2f}", "quantity_base": f"{executed_qty:.8f}", "order_id": order_id, "status": status, "reason": pending.get("reason","")})
                            log(f"Approved BUY executed: id={order_id} status={status}")
                pending = get_pending_proposal(state)  # refresh

            # 1) EXIT MANAGEMENT (if position exists)
            position = state.get("position")
            if position and position.get("symbol") == cfg.symbol:
                peak = float(position.get("peak_price", position.get("entry_price", price)))
                if price > peak:
                    position["peak_price"] = price
                    state["position"] = position
                    save_state(state)

                exit_decision = check_exit(position, price)
                log(f"Position check: {exit_decision.reason}")
                if exit_decision.should_exit:
                    qty = float(position.get("qty", 0))
                    entry = float(position.get("entry_price", 0))
                    # If approval mode on, create sell proposal instead of auto-selling
                    if cfg.approval_mode:
                        pending = get_pending_proposal(state)
                        if pending and pending.get("status") == "PENDING":
                            log(f"Exit signal active but proposal already pending: {pending.get('id')}")
                        else:
                            prop = make_proposal(cfg, side="SELL", price=price, reason=exit_decision.reason, qty=qty, quote_amount_usdt=qty*price)
                            state["pending_proposal"] = prop
                            save_state(state)
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "PROPOSE_SELL", "quote_amount_usdt": f"{qty*price:.2f}", "quantity_base": f"{qty:.8f}", "order_id": prop["id"], "status": "PENDING_APPROVAL", "reason": exit_decision.reason})
                            log(f"SELL proposal created (awaiting dashboard approval): {prop['id']}")
                    else:
                        log(f"EXIT trigger ({exit_decision.exit_type}). Selling qty={qty} {cfg.symbol}")
                        result = place_or_simulate_sell(client, cfg, qty, price)
                        order_id = result.get("orderId", "")
                        status = result.get("status", "")
                        executed_qty = float(result.get("executedQty", qty) or qty)
                        cum_quote = float(result.get("cummulativeQuoteQty", executed_qty * price) or (executed_qty * price))
                        realized_pnl = cum_quote - (entry * executed_qty)
                        state = clear_position(state, realized_pnl_usdt=realized_pnl)
                        save_state(state)
                        journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": f"SELL_{exit_decision.exit_type}", "quote_amount_usdt": f"{cum_quote:.2f}", "quantity_base": f"{executed_qty:.8f}", "order_id": order_id, "status": status, "reason": f"{exit_decision.reason} | realized_pnl_usdt={realized_pnl:.4f}"})
                        log(f"Exit complete: id={order_id} status={status} pnl_usdt={realized_pnl:.4f}")
                    consecutive_errors = 0
                else:
                    journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "HOLD", "quote_amount_usdt": 0, "quantity_base": position.get("qty", 0), "order_id": "", "status": "HOLDING", "reason": exit_decision.reason})
                    consecutive_errors = 0
            else:
                # No open position -> evaluate entry
                pending = get_pending_proposal(state)
                if pending and pending.get("status") == "PENDING" and pending.get("side") == "BUY":
                    log(f"BUY proposal pending dashboard approval: {pending.get('id')} expires={pending.get('expires_at_utc')}")
                    consecutive_errors = 0
                else:
                    if cfg.strategy_mode == "signal":
                        should_buy, strat_reason = get_signal_decision(client, cfg)
                    else:
                        strat = decide_dca(current_price=price, last_buy_price=state.get("last_buy_price"), drop_pct_to_buy=cfg.drop_pct_to_buy)
                        should_buy, strat_reason = strat.should_buy, strat.reason

                    log(f"Price={price} {cfg.symbol} | free_{cfg.quote_asset}={quote_bal:.4f} | spent_today={float(state.get('spent_today_usdt',0.0)):.2f} | strategy={cfg.strategy_mode} | {'BUY' if should_buy else 'WAIT'} | {strat_reason}")

                    if not should_buy:
                        journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "SKIP", "quote_amount_usdt": 0, "quantity_base": 0, "order_id": "", "status": "SKIPPED", "reason": strat_reason})
                        consecutive_errors = 0
                    else:
                        risk = check_risk(buy_amount_usdt=cfg.buy_amount_usdt, max_order_usdt=cfg.max_order_usdt, max_daily_spend_usdt=cfg.max_daily_spend_usdt, min_usdt_reserve=cfg.min_usdt_reserve, quote_free_balance=quote_bal, spent_today_usdt=float(state.get("spent_today_usdt", 0.0)))
                        if not risk.ok:
                            log(f"RISK BLOCK: {risk.reason}")
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "BLOCKED", "quote_amount_usdt": cfg.buy_amount_usdt, "quantity_base": 0, "order_id": "", "status": "BLOCKED", "reason": risk.reason})
                            consecutive_errors = 0
                        elif cfg.approval_mode:
                            prop = make_proposal(cfg, side="BUY", price=price, reason=strat_reason, qty=cfg.buy_amount_usdt/price if price>0 else 0, quote_amount_usdt=cfg.buy_amount_usdt)
                            state["pending_proposal"] = prop
                            save_state(state)
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "PROPOSE_BUY", "quote_amount_usdt": f"{cfg.buy_amount_usdt:.2f}", "quantity_base": f"{(cfg.buy_amount_usdt/price if price>0 else 0):.8f}", "order_id": prop["id"], "status": "PENDING_APPROVAL", "reason": strat_reason})
                            log(f"BUY proposal created (awaiting dashboard approval): {prop['id']} | {strat_reason}")
                            consecutive_errors = 0
                        else:
                            log(f"Risk OK. Placing {'SIMULATED' if cfg.dry_run else 'REAL'} market buy: {cfg.buy_amount_usdt} {cfg.quote_asset} of {cfg.symbol}")
                            result = place_or_simulate_buy(client, cfg, price)
                            order_id = result.get("orderId", "")
                            status = result.get("status", "")
                            executed_qty = float(result.get("executedQty", 0) or (cfg.buy_amount_usdt / price))
                            cum_quote = float(result.get("cummulativeQuoteQty", cfg.buy_amount_usdt) or cfg.buy_amount_usdt)
                            log(f"Order result: id={order_id} status={status} executedQty={executed_qty} quote={cum_quote}")
                            state = record_buy(state, symbol=cfg.symbol, amount_usdt=cum_quote, price=price, qty=executed_qty, stop_loss_pct=cfg.stop_loss_pct, take_profit_pct=cfg.take_profit_pct, trailing_stop_pct=cfg.trailing_stop_pct)
                            save_state(state)
                            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": price, "action": "BUY", "quote_amount_usdt": f"{cum_quote:.2f}", "quantity_base": f"{executed_qty:.8f}", "order_id": order_id, "status": status, "reason": strat_reason})
                            consecutive_errors = 0

        except BinanceAPIError as e:
            consecutive_errors += 1
            log(f"Binance API error ({consecutive_errors}/{cfg.max_consecutive_errors}): {e}")
            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": "", "action": "ERROR", "quote_amount_usdt": 0, "quantity_base": 0, "order_id": "", "status": "ERROR", "reason": str(e)})
        except Exception as e:
            consecutive_errors += 1
            log(f"Unexpected error ({consecutive_errors}/{cfg.max_consecutive_errors}): {e}")
            journal({"timestamp_utc": _now(), "mode": "DRY_RUN" if cfg.dry_run else "LIVE", "symbol": cfg.symbol, "price": "", "action": "ERROR", "quote_amount_usdt": 0, "quantity_base": 0, "order_id": "", "status": "ERROR", "reason": str(e)})

        if consecutive_errors >= cfg.max_consecutive_errors:
            log("Too many consecutive errors. Stopping bot for safety.")
            break

        elapsed = time.time() - cycle_started
        sleep_for = max(1, cfg.interval_seconds - int(elapsed))
        log(f"Next check in {sleep_for} seconds...")
        for _ in range(sleep_for):
            if not running:
                break
            time.sleep(1)
    log("Bot stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
