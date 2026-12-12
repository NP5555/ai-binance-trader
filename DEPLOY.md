# Deploy Guide (Vercel Frontend + Oracle Free VPS Backend/Bot)

## Architecture
- **Frontend (Vercel):** `frontend/` static dashboard UI
- **Backend (Oracle VPS):** `dashboard.py` API (`/api/status`, `/api/health`) reads bot state/journal
- **Bot (Oracle VPS):** `bot.py` runs 24/7 (DRY_RUN first), writes `state.json` and `trade_journal.csv`

---

## 1) Oracle Free VPS (backend + bot)

### A. Copy project to VPS
```bash
# on VPS
sudo apt update && sudo apt install -y python3 git
git clone <YOUR_REPO_URL> ai-binance-trader
cd ai-binance-trader
cp .env.example .env
nano .env
```

Set:
```env
BINANCE_API_KEY=...
BINANCE_API_SECRET=...
DRY_RUN=true          # start safe
# for $10 test later (after DRY_RUN checks)
BUY_AMOUNT_USDT=10
MAX_ORDER_USDT=10
MAX_DAILY_SPEND_USDT=10
MIN_USDT_RESERVE=0
DASHBOARD_HOST=0.0.0.0
DASHBOARD_PORT=8000
```

### B. Test
```bash
python3 check_connection.py
python3 scanner.py --symbol BTCUSDT --interval 1h --confirm-interval 15m
python3 backtest.py --symbol BTCUSDT --interval 1h --days 30 --strategy signal
```

### C. Run dashboard API (backend)
```bash
nohup python3 dashboard.py > dashboard.log 2>&1 &
curl http://127.0.0.1:8000/api/health
```

Open VPS firewall/security list for port 8000 (or use Nginx reverse proxy on 80/443).

### D. Run bot (DRY_RUN first)
```bash
nohup python3 bot.py > bot.log 2>&1 &
tail -f bot.log
```

### E. (Recommended) use systemd services
Create services so bot/dashboard auto-restart.

`/etc/systemd/system/binance-bot.service`
```ini
[Unit]
Description=AI Binance Bot
After=network.target

[Service]
WorkingDirectory=/home/ubuntu/ai-binance-trader
ExecStart=/usr/bin/python3 bot.py
Restart=always
RestartSec=5
User=ubuntu

[Install]
WantedBy=multi-user.target
```

`/etc/systemd/system/binance-dashboard.service`
```ini
[Unit]
Description=AI Binance Dashboard API
After=network.target

[Service]
WorkingDirectory=/home/ubuntu/ai-binance-trader
ExecStart=/usr/bin/python3 dashboard.py
Restart=always
RestartSec=5
User=ubuntu

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now binance-bot binance-dashboard
sudo systemctl status binance-bot binance-dashboard
```

---

## 2) Vercel (frontend)

1. Push this project to GitHub.
2. In Vercel: **New Project** -> import repo.
3. Set **Root Directory** to `frontend`.
4. Framework preset: **Other** (static). No build command.
5. Deploy.
6. Open Vercel URL, set **API URL** to your VPS backend:
   - `http://YOUR_VPS_IP:8000` (quick)
   - or `https://your-domain` (recommended with HTTPS)

The frontend saves API URL in browser localStorage.

---

## 3) CORS / Security notes
- `dashboard.py` currently allows CORS `*` by default (`CORS_ALLOW_ORIGIN=*`) for easy setup.
- Better: set `CORS_ALLOW_ORIGIN=https://your-vercel-app.vercel.app`
- Use HTTPS (Nginx + Certbot) for public access.
- Do **not** expose Binance API keys in frontend.
- Keep Binance API key: Spot-only as needed, **Withdrawals OFF**, IP restricted.

---

## 4) Tomorrow's go-live checklist ($10 test)
- [ ] `.env` keys added on VPS (not in Git)
- [ ] `DRY_RUN=true` tested
- [ ] `check_connection.py` passes
- [ ] Backtest reviewed (fees/slippage included)
- [ ] Bot + dashboard running on VPS
- [ ] Vercel frontend connected to VPS API
- [ ] Only then set `DRY_RUN=false` for small $10 test (money you can afford to lose)
