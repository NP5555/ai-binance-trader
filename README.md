<div align="center">

# ⚡ AI Binance Trader Bot

### Smart Spot Trading Bot + Live Dashboard — with Human Approval Mode

**Scan. Propose. You approve. Bot executes.**

[![Live Dashboard](https://img.shields.io/badge/Live-Dashboard-F0B90B?style=for-the-badge&logo=vercel&logoColor=black)](https://binance-trader-np.vercel.app/)
[![Binance Spot](https://img.shields.io/badge/Binance-Spot_Only-F0B90B?style=for-the-badge&logo=binance&logoColor=black)](https://www.binance.com/)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/Safety-DRY__RUN_First-2BD97C?style=for-the-badge)](#-safety-first)

<br/>

<img src="docs/screenshots/dashboard-hero.png" alt="AI Binance Bot Dashboard" width="100%" />

<br/>

*A live, approval-first Binance Spot trading bot with a real-time dashboard, risk controls, and strategy signals.*

</div>

---

## ✨ Why this bot

Most trading bots fail users by being too aggressive, too opaque, or too risky.  
This one is built around a safer workflow:

> **Market Scan → Strategy Signal → Risk Check → Trade Proposal → You Approve/Reject → Bot Executes**

No blind auto-trading. No withdrawals. No leverage. No fake profit promises.

---

## 🖥️ Live Dashboard

The dashboard gives you a clean real-time control center:

- 📡 **Live market scan** (Binance Spot public data)
- 🧠 **Signal + reasons** (RSI / EMA / trend / confirmation)
- ✅ **Approve / Reject** trade proposals
- ⏸️ **Pause / Resume** bot
- 📊 **PnL, win rate, position, journal** at a glance
- 🔔 **Toast notifications** for actions/errors
- 🔒 **No API secrets shown**
- ⬛ **RawBlock / Black theme** — brutalist black-on-white, square corners, 1px/3px/5px borders (see [`.design/`](./.design/))
- 🔑 **Password gate** on the dashboard UI (client-side only — API endpoints are not protected by it)

<p align="center">
  <img src="docs/screenshots/dashboard-full.png" alt="Dashboard full view" width="100%" />
</p>

### 🔑 Password Gate

The dashboard opens on a RawBlock "LOCKED" screen and unlocks for the current browser tab session (closing the tab locks it again).

<p align="center">
  <img src="docs/screenshots/dashboard-lock.png" alt="Dashboard password gate" width="100%" />
</p>

- Only a SHA-256 hash is stored in the frontend (`GATE_PASSWORD_SHA256` in `frontend/index.html`) — the plaintext password is not in the repo.
- To change the password, replace that constant with the SHA-256 hash of your new password.
- **Limitation:** this is a **client-side UI gate only**. It hides the dashboard UI, but the backend `/api/*` endpoints are not protected by it. Real security needs HTTPS plus server-side authentication.

---

## 🧠 Core Features

| Feature | What it does |
|---|---|
| **Approval Mode** | Bot proposes trades; you approve/reject from dashboard |
| **Spot-Only** | Binance Spot only (no futures/margin/leverage) |
| **DRY_RUN First** | Simulate before using real money |
| **Strategy Signals** | RSI + EMA + trend + multi-timeframe confirmation |
| **Risk Controls** | Max order, daily spend cap, reserve, SL/TP/trailing stop |
| **Live Dashboard** | Real-time status, signal, position, trade journal |
| **Manual Controls** | Pause/Resume bot, Propose Now, Refresh + Scan |
| **Backtest + Scanner** | Test strategy on historical candles before live use |
| **Vercel + VPS Ready** | Frontend on Vercel, bot/API on Oracle VPS |

---

## 🔒 Safety First

This project is designed to be **beginner-safer**:

- ✅ `DRY_RUN=true` by default
- ✅ **Spot only** (no futures, no margin, no leverage)
- ✅ **Withdrawals OFF** (recommended on Binance API key)
- ✅ **Approval Mode ON** by default
- ✅ Daily spend / order limits / reserve balance
- ✅ Stop-loss, take-profit, trailing stop
- ✅ Trade journal + state tracking

> ⚠️ **No profit guarantees.** Trading can result in partial or total loss. Use only money you can afford to lose.

---

## 🏗️ Architecture

```text
┌──────────────────────────┐        HTTPS         ┌──────────────────────────────┐
│   Vercel Frontend        │  ─────────────────▶  │  Oracle VPS (Backend/Bot)    │
│   dashboard UI           │  /api proxy           │  dashboard.py  (API/UI API)  │
│   (frontend/)            │  ◀─────────────────  │  bot.py        (trader loop) │
└──────────────────────────┘                       │  state.json + trade_journal  │
                                                   └──────────────┬───────────────┘
                                                                  │
                                                                  ▼
                                                    Binance Spot API (public + private)
```

---

## 🚀 Quick Start (Local)

### 1) Clone
```bash
git clone https://github.com/NP5555/ai-binance-trader.git
cd ai-binance-trader
```

### 2) Configure
```bash
cp .env.example .env
```
Add your Binance keys (or leave empty for public scan/dashboard testing):

```env
BINANCE_API_KEY=
BINANCE_API_SECRET=
DRY_RUN=true
APPROVAL_MODE=true
BUY_AMOUNT_USDT=10
MAX_DAILY_SPEND_USDT=10
```

### 3) Run checks
```bash
python3 check_connection.py
python3 scanner.py --symbol BTCUSDT --interval 1h --confirm-interval 15m
python3 backtest.py --symbol BTCUSDT --interval 1h --days 30 --strategy signal
```

### 4) Start dashboard
```bash
python3 dashboard.py
```
Open: `http://localhost:8000`

### 5) Start bot (DRY_RUN)
```bash
python3 bot.py
```

---

## 📡 API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/health` | GET | Health check |
| `/api/status` | GET | Bot config/state/summary/journal |
| `/api/status?scan=1` | GET | Status + live market scan |
| `/api/proposal/approve` | POST | Approve pending proposal |
| `/api/proposal/reject` | POST | Reject pending proposal |
| `/api/proposal/create` | POST | Manual scan + create proposal (if rules pass) |
| `/api/bot/pause` | POST | Pause bot cycles |
| `/api/bot/resume` | POST | Resume bot cycles |

---

## ⚙️ Strategy Modes

### `signal` (recommended)
Uses market structure + indicators to propose trades:
- RSI (momentum)
- EMA 20/50 (trend)
- Multi-timeframe confirmation (e.g. 1h + 15m)
- Risk checks before proposal/execution

### `dca`
Simple interval-based buys (with optional dip condition) — useful for testing.

---

## 🛡️ Risk Controls

```env
BUY_AMOUNT_USDT=10
MAX_ORDER_USDT=10
MAX_DAILY_SPEND_USDT=10
MIN_USDT_RESERVE=0

STOP_LOSS_PCT=1.5
TAKE_PROFIT_PCT=3.0
TRAILING_STOP_PCT=1.0
MAX_DAILY_LOSS_USDT=5
MAX_CONSECUTIVE_LOSSES=3
```

The bot also uses:
- cooldowns
- position checks
- approval gate (default ON)
- slippage/fee-aware backtest settings

---

## 🌐 Deploy (Vercel + Oracle VPS)

### Frontend (Vercel)
- Import GitHub repo
- Set **Root Directory** to `frontend`
- Deploy

### Backend/Bot (Oracle VPS)
- Copy project to a **new folder** (do not mix with other bots)
- Create `.env` on VPS
- Run `dashboard.py` as a service
- Run `bot.py` as a service (after keys/checks)

See: [`DEPLOY.md`](./DEPLOY.md)

---

## 📁 Project Structure

```text
ai-binance-trader/
├── bot.py                  # Main trading loop (approval-aware)
├── dashboard.py            # Dashboard + API server
├── scanner.py              # Live signal scanner
├── backtest.py             # Historical backtest
├── config.py               # Env/config loader
├── risk.py                 # Risk + state management
├── binance_client.py       # Binance API client
├── frontend/               # Vercel frontend
│   ├── index.html
│   ├── favicon.svg
│   └── vercel.json
├── docs/
│   ├── trading_playbook.md
│   └── screenshots/
├── .design/                # RawBlock theme source (DESIGN.md + black variant notes)
├── skills/                 # Trading skill references
└── DEPLOY.md
```

---

## 🧩 Skills Included

This repo includes trading skill references to guide safe usage and strategy:
- `skills/core-trader-skills`
- `skills/professional-trader-skills`
- `skills/day-trader-skill`
- `skills/crypto-day-trader-skill`

Also available as a separate publishable skill package:
**`BINANCE-trader-skill`** (SKILL.md + references + safety workflow)

---

## ✅ Recommended First-Week Plan ($10 test)

1. Add Binance API keys (Spot read/trade as needed, **Withdrawals OFF**)
2. Keep `DRY_RUN=true` and run for observation
3. Use **Approval Mode** (default ON)
4. Review proposals, signals, and journal
5. Only then consider a tiny live test ($10) if you accept the risk

---

## ⚠️ Disclaimer

This project is for **educational and experimental purposes only**.  
It is **not financial advice**. Crypto trading is risky and volatile.  
No strategy, signal, bot, or AI can guarantee profits.

---

<div align="center">

**Built with safety first. Trade small. Review everything.**

</div>
