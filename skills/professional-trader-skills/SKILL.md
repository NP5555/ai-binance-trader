---
name: professional-trader-skills
description: Essential trader skills (analysis, research, focus, self-control, record keeping, discipline) mapped to concrete bot rules and review routines.
---

# Essential Professional Trader Skills (Bot Operating Rules)

## 1. Analyzing Data Effectively
- Use charts/indicators quickly but consistently.
- Confirm signals with multiple factors (trend + RSI + volume).
- Do not act on one indicator alone.

**In this project:** `scanner.py` uses EMA trend, RSI(14), volume ratio, and optional multi-timeframe confirmation.

## 2. Conducting Thorough Research
- Know what moves the asset (macro/news/earnings/events).
- Track catalysts and avoid blind trading into major events.
- For crypto: monitor funding/volatility/news context (use crypto-day-trader-skill analysis modules).

**In this project:** use `skills/crypto-day-trader-skill/trader-news` and `trader-funding` as research context (analysis only).

## 3. Enhancing Focus
- Focus on a small universe (start with BTCUSDT/ETHUSDT).
- Avoid scanning too many random pairs.
- Only act on setups matching defined criteria.

**In this project:** default `SYMBOL=BTCUSDT`; scanner supports one symbol at a time.

## 4. Mastering Self-Control
- Follow the plan; no emotional overrides.
- Use predefined stop-loss/take-profit.
- Accept small losses as part of the process.

**In this project:** `STOP_LOSS_PCT`, `TAKE_PROFIT_PCT`, `TRAILING_STOP_PCT`, `MAX_DAILY_SPEND_USDT`.

## 5. Staying Organized (Record Keeping)
- Log every trade and decision.
- Review outcomes and mistakes regularly.
- Improve based on evidence.

**In this project:** `trade_journal.csv`, `state.json`, `backtest.py`, `report.py`.

## 6. Discipline
- Respect limits even after wins/losses.
- No revenge trading, no overleveraging.
- Wait for confirmation.

**In this project:** risk gateway blocks unsafe trades; bot stops on repeated errors; DRY_RUN default.

## 7. Practice Safely
- Start with paper/dry-run.
- Then tiny live size ($10 test only if affordable to lose).
- Scale only after evidence.

**Command sequence:**
```bash
python3 scanner.py --symbol BTCUSDT --interval 1h
python3 backtest.py --symbol BTCUSDT --interval 1h --days 30 --strategy signal
python3 check_connection.py
python3 bot.py   # DRY_RUN=true
```
