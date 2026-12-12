"""
Read-only connection check.
Verifies API key works and can read balances/prices WITHOUT placing any orders.
"""
from binance_client import BinanceAPIError, BinanceClient
from config import load_config, validate_config


def main() -> int:
    cfg = load_config()
    errors = validate_config(cfg)
    if errors:
        print("Configuration errors:")
        for e in errors:
            print(f" - {e}")
        print("\nCopy .env.example to .env and fill in your values.")
        return 1

    client = BinanceClient(cfg.api_key, cfg.api_secret, cfg.base_url)
    print(f"Base URL: {cfg.base_url}")
    print(f"Symbol:   {cfg.symbol}")
    print()

    try:
        client.ping()
        print("[OK] Ping successful.")
    except Exception as e:
        print(f"[FAIL] Ping failed: {e}")
        return 1

    try:
        price = client.ticker_price(cfg.symbol)
        print(f"[OK] {cfg.symbol} price: {price}")
    except Exception as e:
        print(f"[FAIL] Price fetch failed: {e}")
        return 1

    try:
        account = client.account()
        can_trade = account.get("canTrade")
        print(f"[OK] Account read successful. canTrade={can_trade} (this is account capability; your API key permissions may be stricter).")
        balances = client.get_balances()
        if not balances:
            print("[OK] No non-zero balances found (or account empty).")
        else:
            print("[OK] Non-zero balances:")
            for asset, b in sorted(balances.items()):
                print(f"     - {asset}: free={b['free']} locked={b['locked']} total={b['total']}")
    except BinanceAPIError as e:
        print(f"[FAIL] Account read failed: {e}")
        print("Check: API key/secret, IP restriction, and that 'Enable Reading' is ON.")
        return 1
    except Exception as e:
        print(f"[FAIL] Account read failed: {e}")
        return 1

    print()
    print("Connection check complete. No orders were placed.")
    print("If this worked, you can run the bot in DRY_RUN mode next: python3 bot.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
