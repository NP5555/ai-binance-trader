"""
Risk-gateway check for a trade proposal (no order placed).

Use this to connect an AI/skill decision to the Binance bot safely:
- the skill/agent proposes a trade
- this script validates it against live balance + risk limits
- you review the result before enabling any execution

Example:
  python3 propose_trade.py --symbol BTCUSDT --side BUY --amount-usdt 10 --reason "Scanner+entry confirmed"
"""
import argparse
import json

from binance_client import BinanceAPIError, BinanceClient
from config import load_config, validate_config
from risk import check_risk, load_state


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default=None)
    parser.add_argument("--side", default="BUY", choices=["BUY"])
    parser.add_argument("--amount-usdt", type=float, default=None)
    parser.add_argument("--reason", default="Manual/skill proposal")
    args = parser.parse_args()

    cfg = load_config()
    errors = validate_config(cfg)
    if errors:
        print("Configuration errors:")
        for e in errors:
            print(f" - {e}")
        return 1

    symbol = (args.symbol or cfg.symbol).upper()
    amount = args.amount_usdt if args.amount_usdt is not None else cfg.buy_amount_usdt

    if symbol != cfg.symbol:
        print(f"Note: proposal symbol {symbol} differs from configured SYMBOL {cfg.symbol}. Using proposal symbol for price check.")

    client = BinanceClient(cfg.api_key, cfg.api_secret, cfg.base_url)
    state = load_state()

    try:
        price = client.ticker_price(symbol)
        quote_bal = client.get_asset_balance(cfg.quote_asset)
        free = float(quote_bal.get("free", 0.0))
    except BinanceAPIError as e:
        print(f"Binance error: {e}")
        return 1

    decision = check_risk(
        buy_amount_usdt=amount,
        max_order_usdt=cfg.max_order_usdt,
        max_daily_spend_usdt=cfg.max_daily_spend_usdt,
        min_usdt_reserve=cfg.min_usdt_reserve,
        quote_free_balance=free,
        spent_today_usdt=float(state.get("spent_today_usdt", 0.0)),
    )

    proposal = {
        "symbol": symbol,
        "side": args.side,
        "amount_usdt": amount,
        "reason": args.reason,
        "current_price": price,
        "quote_free_balance": free,
        "spent_today_usdt": state.get("spent_today_usdt", 0.0),
        "risk_approved": decision.ok,
        "risk_reason": decision.reason,
        "mode_note": "DRY_RUN is ON in config" if cfg.dry_run else "DRY_RUN is OFF (live mode configured)",
    }
    print(json.dumps(proposal, indent=2))
    print()
    print("APPROVED by risk gateway" if decision.ok else "BLOCKED by risk gateway")
    print(decision.reason)
    print()
    print("No order was placed. To execute manually, use the bot (DRY_RUN first) or your own approved flow.")
    return 0 if decision.ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
