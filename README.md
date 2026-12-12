# AI Binance Trader Bot (Spot DCA) — Safe Starter

A small **Binance Spot** trading bot (Python) that can trade on your behalf **only when you explicitly enable it**.

It is built with safety defaults:
- **Spot only** (no futures, no margin, no leverage)
- **DRY_RUN=true by default** (no real orders)
- **No withdrawal capability** (the bot never calls withdrawal APIs; keep withdrawals disabled on your Binance API key too)
- Risk checks before every buy (max order, daily spend cap, reserve balance)
- Trade journal (`trade_journal.csv`) and local state (`state.json`)

> **Important:** This bot is a technical tool, not financial advice and not a profit guarantee. Crypto trading can lose money. Start with read-only + dry-run/testnet.

## 1) Setup

### Prerequisites
- Python 3.10+ (`python3 --version`)
- A Binance account
- A Binance API key (start with **Enable Reading** only)

### Create your config
```bash
cd /home/naeem/ai-binance-trader
cp .env.example .env
```

Edit `.env` and set:
- `BINANCE_API_KEY=...`
- `BINANCE_API_SECRET=...`

Keep `DRY_RUN=true` until you have tested everything.

## 2) Binance API key settings (recommended)

In Binance API Management:
- **Enable Reading:** ON
- **Spot & Margin Trading:** OFF (for first test). Enable only later for a small live pilot.
- **Futures:** OFF
- **Withdrawals:** OFF (never enable)
- **IP Restriction:** trusted IPs only (recommended)

## 3) Check connection (read-only, no orders)

```bash
cd /home/naeem/ai-binance-trader
python3 check_connection.py
```

This confirms the bot can read your balance and price data.

## 4) Run in DRY-RUN mode (safe simulation)

```bash
cd /home/naeem/ai-binance-trader
python3 bot.py
```

What happens in DRY_RUN:
- Fetches real market price and your real balance (read-only)
- Evaluates the DCA strategy + risk limits
- **Simulates** buys (no real order)
- Writes decisions to `trade_journal.csv`

Stop with `Ctrl+C`.

## 5) Strategy (Simple DCA / accumulate)

The starter strategy is intentionally simple:
- Buys a fixed amount (`BUY_AMOUNT_USDT`) of `SYMBOL` (default `BTCUSDT`)
- Every `INTERVAL_SECONDS`
- Optional dip rule: only buy if price dropped `DROP_PCT_TO_BUY`% from last buy price (`0` = buy every interval)

Risk controls applied before every buy:
- `MAX_ORDER_USDT` hard cap per order
- `MAX_DAILY_SPEND_USDT` daily cap (UTC day)
- `MIN_USDT_RESERVE` keeps some USDT untouched
- Bot stops after `MAX_CONSECUTIVE_ERRORS`

## 6) Testnet (optional, for order testing)

Binance Spot testnet is useful for testing order flow without real money.
- Set `USE_TESTNET=true` in `.env`
- Use testnet API keys/base URL as per Binance Spot Testnet docs
- Then run `python3 bot.py`

Note: Testnet balances/data are separate from real Binance.

## 7) Going live (only after testing)

Only do this after DRY_RUN/testnet checks pass and you accept the risk:

1. In Binance API Management, create/use a key with **Spot trading enabled** (still no withdrawals), IP-restricted.
2. In `.env`:
   - `DRY_RUN=false`
   - `USE_TESTNET=false`
   - Keep amounts small (`BUY_AMOUNT_USDT`, `MAX_DAILY_SPEND_USDT`, `MAX_ORDER_USDT`)
3. Run:
```bash
python3 bot.py
```
The bot shows a 10-second warning before live mode.

## Files

- `bot.py` - main loop
- `check_connection.py` - read-only connection test (no orders)
- `config.py` - env config + validation
- `binance_client.py` - minimal signed Binance Spot API client
- `strategy_dca.py` - simple DCA decision logic
- `risk.py` - risk checks + daily spend state
- `trade_journal.csv` - created at runtime (actions/log)
- `state.json` - created at runtime (last buy / daily spend)

## Safety checklist (before real money)
- [ ] `DRY_RUN` tested
- [ ] Read-only connection check passed
- [ ] Withdrawals permission OFF
- [ ] IP restriction enabled
- [ ] Spot-only, no leverage
- [ ] Small limits configured
- [ ] You understand you can lose money
- [ ] You can stop the bot (Ctrl+C) and disable the API key on Binance

## Disclaimer
This software is provided for educational/technical use. It is not investment advice. No guarantee of profit. Use at your own risk.

## 8) Integrated skill packs (added)

This project includes the skill packs you requested:
- `skills/day-trader-skill/` (from https://github.com/jakeschincariol/day-trader-skill) — US-stock oriented analysis/discipline skills
- `skills/crypto-day-trader-skill/` (from https://github.com/AtiqMunawwar/crypto-day-trader-skill) — Binance USDT-M futures-oriented crypto skills (use as analysis/planning; **not Spot execution**)

See `SKILL_INTEGRATION.md` for safe usage.

### Risk-check a skill/agent trade proposal (no order placed)
```bash
python3 propose_trade.py --symbol BTCUSDT --side BUY --amount-usdt 10 --reason "skill signal"
```
This checks the proposal against your live balance and risk limits and prints APPROVED/BLOCKED. It does **not** place an order.

## 9) Binance Spot scanner (new)

Scan public Binance Spot market data (no API key needed for public price/klines) and get a conservative BUY/WAIT proposal:

```bash
cd /home/naeem/ai-binance-trader
python3 scanner.py --symbol BTCUSDT --interval 1h
```

JSON output:
```bash
python3 scanner.py --symbol ETHUSDT --interval 15m --json
```

If the scanner outputs `BUY`, validate it with the risk gateway before any execution:
```bash
python3 propose_trade.py --symbol BTCUSDT --side BUY --amount-usdt 10 --reason "scanner 1h signal"
```

Then run the bot in `DRY_RUN=true` mode. The scanner is informational only (no profit guarantee).

## Context file
Read `BOT_CONTEXT.md` before running/changing the bot (full project context, safety rules, commands, and limitations).

## 10) Local dashboard (localhost)

Run the dashboard:
```bash
cd /home/naeem/ai-binance-trader
python3 dashboard.py
```
Open: http://localhost:8000

What it shows:
- DRY_RUN/LIVE mode, symbol, strategy
- Realized PnL, win rate, wins/losses, sell trades
- Open position (entry/qty/peak/SL/TP/trail)
- Live scan (price, RSI/EMA, BUY/WAIT signal) via "Refresh + Scan"
- Recent journal events from `trade_journal.csv`

Notes:
- Uses stdlib Python (no extra dependencies) so it runs immediately.
- Reads local `state.json` and `trade_journal.csv`; does not expose API secrets.
- For Oracle Free VPS deployment, run bot + dashboard on the VPS and set:
  - `DASHBOARD_HOST=0.0.0.0`
  - `DASHBOARD_PORT=8000` (or your chosen port)
  Then open `http://<vps-ip>:8000` (add firewall/security group rule).
