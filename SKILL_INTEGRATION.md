# Skill Integration (Binance Bot)

This project now includes the two skill packs you requested:

1. **day-trader-skill** (US-stock oriented)
   - Source: https://github.com/jakeschincariol/day-trader-skill
   - Local copy: `skills/day-trader-skill/`

2. **crypto-day-trader-skill** (Binance USDT-M futures oriented)
   - Source: https://github.com/AtiqMunawwar/crypto-day-trader-skill
   - Local copy: `skills/crypto-day-trader-skill/`

## Important compatibility/safety notes

### A) day-trader-skill
- Primarily designed for **US stock** workflows (Yahoo Finance/Nasdaq/SEC/Alpaca-oriented).
- Useful for: analysis discipline, risk/budget/entry/exit thinking.
- Not a direct Binance Spot execution engine.

### B) crypto-day-trader-skill
- Designed for **Binance USDT-M perpetual futures** (leverage, liquidation, funding, futures order tickets).
- Useful for: crypto market scanning, funding/OI context, structured trade planning.
- **Not the same as Binance Spot.** Do not use futures/leverage execution on a small account unless you fully understand the risk.

### C) This project bot (the safe execution base)
- This project's bot is **Binance Spot only** (`bot.py`), with `DRY_RUN=true` by default.
- It has no withdrawal calls and enforces risk limits before buys.

## Safe way to use all of this together

Use this pattern:

1. **Skills/agent analyze** (signals, setup, news/funding context, entry/exit plan).
2. **Proposal is checked** by this project's Binance Spot risk gateway.
3. **Execution happens only through** `bot.py` in DRY_RUN/testnet first (or a manually approved small live pilot).

### Check a proposed Spot trade against real balance + risk limits (no order placed)

```bash
cd /home/naeem/ai-binance-trader
python3 propose_trade.py --symbol BTCUSDT --side BUY --amount-usdt 10 --reason "signal from skill analysis"
```

This prints `risk_approved` / `risk_reason` and does **not** place an order.

## What to use from crypto-day-trader-skill safely (Spot-friendly)

Even though it is futures-focused, you can still use its **public market-data/analysis** ideas safely:
- market scan/context
- funding/OI awareness (risk context)
- entry/exit planning discipline
- time-machine/backtest mindset
- risk checks and journaling discipline

Avoid enabling futures live execution (`trader-broker` live mode) for this starter setup.

## Recommended next integration step (best for your goal)

Build a Binance Spot-native signal module in this project:
- read Binance Spot klines/prices
- compute simple indicators (RSI/EMA/volume)
- output a proposal
- validate with `risk.py` / `propose_trade.py`
- execute only via `bot.py` (DRY_RUN by default)

This gives you a real "agent proposes -> risk gateway decides -> bot executes" flow on Spot.

## 3) core-trader-skills (local project skill)
- Local path: `skills/core-trader-skills/SKILL.md`
- Purpose: enforces risk management, planning, discipline, and journaling rules for this bot.

Use it before changing settings or enabling live trading.
