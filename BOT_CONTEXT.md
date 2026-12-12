# Bot Context (Read This Before Running or Changing the Bot)

## Purpose
This project is a **safe-start Binance Spot trading bot** built for the user.  
Goal: trade on the user's behalf **only when explicitly enabled**, while prioritizing capital protection and measurable performance over "guaranteed profit" claims.

**Important truth:** No bot/skill/AI can guarantee profit. Crypto trading can lose money (including the full test amount).

## User constraints / preferences (from discussion)
- User wants a bot that can trade on Binance on their behalf.
- Start small (example: **$10 test**).
- User asked for "more profitable" improvements: exits, backtest, better signals, and skills.
- Safety-first approach required.

## Current system (implemented)
Project path: `/home/naeem/ai-binance-trader`

### Core behavior
- **Exchange:** Binance **Spot only** (no futures, no margin, no leverage)
- **Default mode:** `DRY_RUN=true` (simulated orders, no real trades)
- **Real trading:** only when `DRY_RUN=false` AND API key has Spot trading permission
- **Withdrawals:** bot never uses withdrawal APIs; user must keep withdrawal permission OFF on Binance API key
- **Risk controls:** max order, daily spend cap, reserve balance, consecutive-error stop
- **Exits:** stop-loss, take-profit, trailing stop
- **Strategies:** `dca` or `signal` (RSI/EMA multi-timeframe confirmation)
- **Backtesting:** historical simulation with fees + slippage
- **Journaling:** `trade_journal.csv` + `state.json` + `report.py`

## Files
- `bot.py` - main trading loop (buy/hold/sell, DRY_RUN-safe)
- `scanner.py` - Binance Spot signal scanner (public klines, BUY/WAIT)
- `backtest.py` - backtest with fees/slippage (no guarantee)
- `propose_trade.py` - risk-gateway check for a proposed trade (no order placed)
- `check_connection.py` - read-only API/balance/price check (no orders)
- `report.py` - summarizes `trade_journal.csv`
- `config.py` - `.env` loading/validation
- `binance_client.py` - minimal Binance Spot REST client (signed requests)
- `risk.py` - risk checks, position state, exit logic
- `strategy_dca.py` - simple DCA rule
- `.env.example` - config template
- `README.md` - setup/usage
- `SKILL_INTEGRATION.md` - how to use skills with this bot
- `AI_Binance_Trading_System_Practical_Blueprint.pdf` (in `/home/naeem/`) - planning blueprint

## Integrated skills
### Vendored external skill packs
- `skills/day-trader-skill/`  
  Source: https://github.com/jakeschincariol/day-trader-skill  
  Note: US-stock oriented; use for analysis/discipline, not direct Binance execution.

- `skills/crypto-day-trader-skill/`  
  Source: https://github.com/AtiqMunawwar/crypto-day-trader-skill  
  Note: Binance USDT-M futures-oriented; use for analysis/context only. Do NOT enable futures/leverage for this starter.

### Local project skills
- `skills/core-trader-skills/SKILL.md`
- `skills/professional-trader-skills/SKILL.md`

## Safe operating pattern (always)
1. **Analyze** (scanner/skills)
2. **Backtest** (fees/slippage included)
3. **Risk-check proposal** (`propose_trade.py`)
4. **Dry-run/paper** (`DRY_RUN=true`)
5. **Small live pilot only after evidence** (`DRY_RUN=false`, Spot-only, no withdrawals, IP restricted)

## $10 test setup (recommended)
Use only money you can afford to lose. No 1-week profit guarantee.

```env
DRY_RUN=true
SYMBOL=BTCUSDT
STRATEGY_MODE=signal
BUY_AMOUNT_USDT=10
MAX_ORDER_USDT=10
MAX_DAILY_SPEND_USDT=10
MIN_USDT_RESERVE=0
STOP_LOSS_PCT=2.0
TAKE_PROFIT_PCT=4.0
TRAILING_STOP_PCT=1.0
SIGNAL_INTERVAL=1h
CONFIRM_INTERVAL=15m
USE_CONFIRMATION=true
```

## Commands
```bash
cd /home/naeem/ai-binance-trader
cp .env.example .env   # fill API keys; keep DRY_RUN=true

python3 scanner.py --symbol BTCUSDT --interval 1h --confirm-interval 15m
python3 backtest.py --symbol BTCUSDT --interval 1h --days 30 --strategy signal
python3 check_connection.py
python3 bot.py
python3 report.py

# Risk-check a manual/skill proposal (no order placed)
python3 propose_trade.py --symbol BTCUSDT --side BUY --amount-usdt 10 --reason "signal"
```

## Binance API safety settings (must follow)
- Enable Reading: ON (start here)
- Spot & Margin Trading: OFF initially; ON only for small controlled pilot
- Futures: OFF
- Withdrawals: **OFF (never enable)**
- IP restriction: trusted IPs only when possible
- Store keys in `.env` (gitignored), never in chat/GitHub/logs

## Known limitations / next improvements
- Live sell quantity precision is simplified (may need LOT_SIZE/stepSize rounding for some pairs/sizes).
- Backtest is an approximation (not tick-perfect; no full order book/slippage model).
- Single-position Spot bot (no portfolio allocator yet).
- No Telegram/Discord alerts yet.
- No web dashboard yet.
- Scanner signals are heuristic, not guaranteed edge.

## If changing the bot
- Keep Spot-only and DRY_RUN default.
- Never add withdrawal functionality.
- Add tests/backtest before enabling new live behavior.
- Update this file when architecture/rules change.

## Dashboard
- `dashboard.py` = localhost dashboard (stdlib, no extra deps)
- Run: `python3 dashboard.py` -> http://localhost:8000
- Shows: PnL/win-loss/trades, open position, config, live signal scan, recent journal events
- Oracle VPS: set `DASHBOARD_HOST=0.0.0.0` and open port 8000

## Reference docs
- `docs/trading_playbook.md` - full trading playbook (strategy, psychology, risk management). Use as operating principles; do not treat as profit guarantee.

## Deployment (prepared)
- Frontend for Vercel: `frontend/` (static, uses API URL setting)
- Backend API for Oracle VPS: `dashboard.py` (`/api/status`, `/api/health`, CORS enabled)
- Bot for Oracle VPS: `bot.py` (run as systemd service)
- Full guide: `DEPLOY.md`
- Tomorrow: add `.env` keys + fund $10, test DRY_RUN, then small live pilot only after checks.
