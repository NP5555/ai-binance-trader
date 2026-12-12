---
name: core-trader-skills
description: Core trading discipline and risk-management checklist for the Binance Spot bot. Use before enabling live trading, when reviewing bot performance, or when changing strategy/risk settings.
---

# Core Trader Skills (Applied to This Bot)

## 1) Risk Management (protect capital first)
- Size positions by risk, not emotion.
- Define stop-loss before entry.
- Cap risk per trade and per day.
- Check risk-to-reward before entering.
- Never use leverage/martingale in this starter setup.

**Bot mapping:** `MAX_ORDER_USDT`, `MAX_DAILY_SPEND_USDT`, `MIN_USDT_RESERVE`, `STOP_LOSS_PCT`, `TAKE_PROFIT_PCT`, `TRAILING_STOP_PCT`, `DRY_RUN`.

## 2) Market Analysis & Research
- Read price action and context (trend vs range).
- Use indicators as confirmation, not certainty.
- Check higher-timeframe trend before lower-timeframe entry.
- Avoid trading during unclear/choppy conditions.

**Bot mapping:** `scanner.py` (RSI/EMA/volume, multi-timeframe confirmation), `backtest.py`.

## 3) Trade Execution & Planning
- Define entry trigger, invalidation (stop), and exit (TP/trail) before trade.
- No improvising mid-trade.
- Prefer no trade over bad trade.

**Bot mapping:** signal rules + exit manager in `bot.py`; proposal check in `propose_trade.py`.

## 4) Discipline & Emotional Control
- Stick to rules during wins/losses.
- No revenge trading after a loss.
- No overtrading.
- Respect daily loss/spend limits.

**Bot mapping:** daily spend cap, consecutive error stop, journal review.

## 5) Patience & Focus
- Wait for setups that match criteria.
- Do not force trades out of boredom.
- Stand aside when signal is WAIT.

**Bot mapping:** scanner returns WAIT; bot skips.

## 6) Record Keeping & Review
- Log every decision/trade.
- Review PnL after fees/slippage.
- Track mistakes and rule violations.
- Improve rules based on evidence.

**Bot mapping:** `trade_journal.csv`, `state.json`, `backtest.py` results.

## Pre-Live Checklist
- [ ] DRY_RUN tested
- [ ] Backtest run on multiple periods
- [ ] Fees/slippage included
- [ ] API key has no withdrawals permission
- [ ] Spot-only, no leverage
- [ ] Small amount you can afford to lose
- [ ] Kill switch plan (stop bot + disable API key)
