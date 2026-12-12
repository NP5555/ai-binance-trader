"""
Localhost dashboard for the AI Binance Spot bot (stdlib, no extra dependencies).

Run:
  python3 dashboard.py
Open:
  http://localhost:8000
"""
import csv
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from config import load_config
from risk import load_state, save_state

JOURNAL_FILE = "trade_journal.csv"


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def read_journal(limit=1000):
    if not os.path.exists(JOURNAL_FILE):
        return []
    rows = []
    with open(JOURNAL_FILE, "r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    return rows[-limit:]


def to_float(v, default=0.0):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:
        return default


def summarize(rows):
    counts = {}
    realized = 0.0
    pnls = []
    equity_curve = []
    cum = 0.0
    for r in rows:
        action = (r.get("action") or "UNKNOWN").upper()
        counts[action] = counts.get(action, 0) + 1
        reason = r.get("reason") or ""
        if action.startswith("SELL_") and "realized_pnl_usdt=" in reason:
            try:
                pnl = float(reason.split("realized_pnl_usdt=")[-1].strip())
                realized += pnl
                pnls.append(pnl)
                cum += pnl
                equity_curve.append({"t": r.get("timestamp_utc", ""), "pnl": round(pnl, 4), "cum": round(cum, 4)})
            except Exception:
                pass
    wins = sum(1 for p in pnls if p > 0)
    losses = sum(1 for p in pnls if p < 0)
    total = len(pnls)
    return {
        "rows": len(rows),
        "action_counts": counts,
        "sell_trades": total,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": round((wins / total * 100), 2) if total else 0.0,
        "realized_pnl_usdt": round(realized, 4),
        "avg_pnl_usdt": round((sum(pnls) / total), 4) if total else 0.0,
        "best_trade_usdt": round(max(pnls), 4) if pnls else 0.0,
        "worst_trade_usdt": round(min(pnls), 4) if pnls else 0.0,
        "equity_curve": equity_curve[-60:],
    }


def safe_config():
    cfg = load_config()
    return {
        "symbol": cfg.symbol,
        "strategy_mode": cfg.strategy_mode,
        "dry_run": cfg.dry_run,
        "use_testnet": cfg.use_testnet,
        "buy_amount_usdt": cfg.buy_amount_usdt,
        "max_order_usdt": cfg.max_order_usdt,
        "max_daily_spend_usdt": cfg.max_daily_spend_usdt,
        "min_usdt_reserve": cfg.min_usdt_reserve,
        "stop_loss_pct": cfg.stop_loss_pct,
        "take_profit_pct": cfg.take_profit_pct,
        "trailing_stop_pct": cfg.trailing_stop_pct,
        "signal_interval": cfg.signal_interval,
        "confirm_interval": cfg.confirm_interval,
        "use_confirmation": cfg.use_confirmation,
        "interval_seconds": cfg.interval_seconds,
        "base_url": cfg.base_url,
        "approval_mode": getattr(cfg, "approval_mode", True),
        "proposal_expires_minutes": getattr(cfg, "proposal_expires_minutes", 30),
    }


def get_live_snapshot():
    """Best-effort live price/signal. Never raises to caller."""
    try:
        from binance_client import BinanceClient
        from scanner import scan_with_confirmation
        cfg = load_config()
        client = BinanceClient(cfg.api_key or "public", cfg.api_secret or "public", cfg.base_url)
        confirm = cfg.confirm_interval if cfg.use_confirmation else None
        result = scan_with_confirmation(client, cfg.symbol, cfg.signal_interval, confirm)
        return {
            "ok": True,
            "price": result.price,
            "signal": result.signal,
            "confidence": result.confidence,
            "score": result.score,
            "rsi_14": result.rsi_14,
            "ema_20": result.ema_20,
            "ema_50": result.ema_50,
            "trend": result.trend,
            "reasons": result.reasons[-4:],
            "interval": result.interval,
            "confirm_interval": result.confirm_interval,
            "confirm_signal": result.confirm_signal,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


def get_status(include_live=False):
    state = load_state()
    rows = read_journal(limit=1000)
    recent = rows[-50:][::-1]
    summary = summarize(rows)
    payload = {
        "ok": True,
        "server_time_utc": _now(),
        "config": safe_config(),
        "state": {
            "date": state.get("date"),
            "spent_today_usdt": state.get("spent_today_usdt", 0.0),
            "realized_pnl_today_usdt": state.get("realized_pnl_today_usdt", 0.0),
            "last_buy_price": state.get("last_buy_price"),
            "last_buy_at": state.get("last_buy_at"),
            "position": state.get("position"),
            "paused": bool(state.get("paused", False)),
        },
        "summary": summary,
        "recent_trades": recent,
        "pending_proposal": state.get("pending_proposal"),
    }
    if include_live:
        payload["live"] = get_live_snapshot()
    return payload


HTML = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>AI Binance Bot Dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    :root{
      --bg:#0B0F17; --bg2:#101722; --card:#141C28; --card2:#182233;
      --border:#243247; --text:#F3F6FA; --muted:#94A3B8;
      --gold:#F0B90B; --gold-soft:rgba(240,185,11,.12);
      --green:#22C55E; --green-soft:rgba(34,197,94,.12);
      --red:#EF4444; --red-soft:rgba(239,68,68,.12);
      --blue:#60A5FA; --radius:14px;
      --shadow:0 1px 2px rgba(0,0,0,.2), 0 8px 24px rgba(0,0,0,.18);
    }
    *{box-sizing:border-box}
    body{margin:0;font-family:Inter,system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:linear-gradient(180deg,#0b1018 0%,#0B0F17 100%);color:var(--text);line-height:1.45}
    .wrap{max-width:1360px;margin:0 auto;padding:24px}
    .topbar{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:20px;flex-wrap:wrap}
    .brand{display:flex;align-items:center;gap:12px}
    .logo{width:40px;height:40px;border-radius:10px;background:var(--gold-soft);display:grid;place-items:center;color:var(--gold);border:1px solid rgba(240,185,11,.25)}
    h1{margin:0;font-size:24px;letter-spacing:-0.02em}
    .sub{color:var(--muted);font-size:13px;margin-top:4px}
    .actions{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
    .btn{background:var(--gold);color:#111827;border:none;padding:10px 14px;border-radius:10px;font-weight:600;font-size:14px;cursor:pointer;transition:opacity .2s,transform .2s}
    .btn:hover{opacity:.92} .btn:active{transform:translateY(1px)}
    .btn:focus-visible,.pill:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
    .btn.secondary{background:#1a2433;color:var(--text);border:1px solid var(--border)}
    .statusline{font-size:12px;color:var(--muted)}
    .grid{display:grid;grid-template-columns:repeat(6,1fr);gap:14px;margin-bottom:14px}
    .card{background:var(--card);border:1px solid var(--border);border-radius:var(--radius);padding:16px;box-shadow:var(--shadow)}
    .kpi .label{font-size:12px;color:var(--muted);display:flex;align-items:center;gap:8px}
    .kpi .value{font-size:28px;font-weight:700;margin-top:8px;letter-spacing:-0.02em}
    .kpi .meta{margin-top:6px;font-size:12px;color:var(--muted)}
    .good{color:var(--green)} .bad{color:var(--red)} .warn{color:var(--gold)}
    .pill{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:999px;font-size:12px;font-weight:700;border:1px solid transparent}
    .pill.dry{background:var(--gold-soft);color:var(--gold);border-color:rgba(240,185,11,.2)}
    .pill.live{background:var(--red-soft);color:#fca5a5;border-color:rgba(239,68,68,.2)}
    .pill.ok{background:var(--green-soft);color:#86efac;border-color:rgba(34,197,94,.2)}
    .pill.neutral{background:#1a2433;color:#cbd5e1;border-color:var(--border)}
    .main{display:grid;grid-template-columns:1.2fr .8fr;gap:14px;margin-bottom:14px}
    .panel-title{font-size:13px;color:var(--muted);margin:0 0 12px 0;font-weight:600;text-transform:uppercase;letter-spacing:.04em}
    .state-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}
    .kv{background:var(--bg2);border:1px solid #1e2a3a;border-radius:10px;padding:10px 12px}
    .kv .k{font-size:11px;color:var(--muted);margin-bottom:4px}
    .kv .v{font-size:14px;font-weight:600;word-break:break-word}
    .reasons{margin:0;padding-left:18px;color:#d7e1ec}
    .reasons li{margin:6px 0;font-size:13px}
    .table-wrap{overflow:auto}
    table{width:100%;border-collapse:collapse;font-size:13px;min-width:860px}
    th,td{padding:10px 10px;border-bottom:1px solid #1f2b3a;text-align:left;vertical-align:top}
    th{color:var(--muted);font-weight:600;font-size:12px}
    tr:hover td{background:#121a25}
    .mono{font-variant-numeric:tabular-nums}
    .empty{color:var(--muted);padding:18px 0}
    .footer{margin-top:14px;color:#7f8ea1;font-size:12px}
    @media (max-width:1100px){.grid{grid-template-columns:repeat(3,1fr)}.main{grid-template-columns:1fr}}
    @media (max-width:700px){.grid{grid-template-columns:repeat(2,1fr)}.wrap{padding:16px}.kpi .value{font-size:24px}}
    @media (max-width:480px){.grid{grid-template-columns:1fr}.state-grid{grid-template-columns:1fr}}
    @media (prefers-reduced-motion: reduce){*{transition:none !important;scroll-behavior:auto !important}}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="topbar">
      <div>
        <div class="brand">
          <div class="logo" aria-hidden="true">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none"><path d="M4 19h16M7 16V9m5 7V5m5 11v-7" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>
          </div>
          <div>
            <h1>AI Binance Bot Dashboard</h1>
            <div class="sub">Live local view of your Spot bot state, trades, and signals. No API secrets shown.</div>
          </div>
        </div>
      </div>
      <div class="actions">
        <span id="modeBadge" class="pill neutral">Loading</span>
        <button class="btn secondary" id="scanBtn" onclick="loadStatus(true)" aria-label="Refresh and run live scan">Refresh + Scan</button>
        <button class="btn" onclick="loadStatus(false)" aria-label="Refresh dashboard">Refresh</button>
      </div>
    </div>
    <div class="statusline" id="lastUpdated">Loading dashboard...</div>

    <div class="grid" style="margin-top:16px">
      <div class="card kpi"><div class="label">Realized PnL</div><div class="value mono" id="pnl">-</div><div class="meta">From SELL trades in journal</div></div>
      <div class="card kpi"><div class="label">Win Rate</div><div class="value mono" id="winrate">-</div><div class="meta" id="wlmeta">Wins / Losses</div></div>
      <div class="card kpi"><div class="label">Sell Trades</div><div class="value mono" id="sells">-</div><div class="meta" id="avgpnl">Avg PnL: -</div></div>
      <div class="card kpi"><div class="label">Open Position</div><div class="value" id="pos">-</div><div class="meta" id="posmeta">-</div></div>
      <div class="card kpi"><div class="label">Spent Today</div><div class="value mono" id="spent">-</div><div class="meta" id="reserve">Reserve: -</div></div>
      <div class="card kpi"><div class="label">Bot Config</div><div class="value" id="symbol" style="font-size:22px">-</div><div class="meta" id="cfgmeta">-</div></div>
    </div>

    <div class="main">
      <div class="card">
        <h2 class="panel-title">Live Market / Signal</h2>
        <div class="state-grid">
          <div class="kv"><div class="k">Price</div><div class="v mono" id="price">Not scanned yet</div></div>
          <div class="kv"><div class="k">Signal</div><div class="v" id="signal">Not scanned yet</div></div>
          <div class="kv"><div class="k">RSI (14)</div><div class="v mono" id="rsi">-</div></div>
          <div class="kv"><div class="k">Trend</div><div class="v" id="trend">-</div></div>
          <div class="kv"><div class="k">EMA 20 / 50</div><div class="v mono" id="emas">-</div></div>
          <div class="kv"><div class="k">Confirmation</div><div class="v" id="confirm">-</div></div>
        </div>
        <div style="margin-top:14px">
          <div class="k" style="font-size:11px;color:var(--muted);margin-bottom:6px">Signal reasons</div>
          <ul class="reasons" id="reasons"><li>Click "Refresh + Scan" to fetch live Binance Spot data and signal.</li></ul>
        </div>
      </div>

      <div class="card">
        <h2 class="panel-title">Position / Risk State</h2>
        <div class="state-grid">
          <div class="kv"><div class="k">Position</div><div class="v" id="posState">-</div></div>
          <div class="kv"><div class="k">Entry Price</div><div class="v mono" id="entry">-</div></div>
          <div class="kv"><div class="k">Quantity</div><div class="v mono" id="qty">-</div></div>
          <div class="kv"><div class="k">Peak Price</div><div class="v mono" id="peak">-</div></div>
          <div class="kv"><div class="k">SL / TP / Trail</div><div class="v mono" id="exits">-</div></div>
          <div class="kv"><div class="k">Last Buy</div><div class="v mono" id="lastbuy">-</div></div>
        </div>
        <div style="margin-top:14px" class="kv">
          <div class="k">Safety</div>
          <div class="v" style="font-size:13px;color:#d7e1ec;font-weight:500">Spot-only. No withdrawals. DRY_RUN recommended. Signals are not profit guarantees.</div>
        </div>
      </div>
    </div>

    <div class="card">
      <h2 class="panel-title">Recent Journal Events</h2>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Time (UTC)</th><th>Action</th><th>Price</th><th>Quote USDT</th><th>Qty</th><th>Status</th><th>Reason</th></tr></thead>
          <tbody id="rows"><tr><td colspan="7" class="empty">Loading...</td></tr></tbody>
        </table>
      </div>
      <div class="footer">Tip: keep <code>DRY_RUN=true</code> until backtest + paper results look safe. Dashboard reads local files only.</div>
    </div>
  </div>

<script>
function fmt(n, d=4){ if(n===null||n===undefined||n==='') return '-'; const x=Number(n); return Number.isFinite(x)?x.toFixed(d):String(n); }
function esc(s){ return String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;'); }
async function loadStatus(withScan=false){
  const btn = document.getElementById('scanBtn');
  if(withScan){ btn.disabled=true; btn.textContent='Scanning...'; }
  try{
    const res = await fetch('/api/status' + (withScan ? '?scan=1' : ''));
    const data = await res.json();
    const cfg = data.config || {}; const st = data.state || {}; const sum = data.summary || {}; const pos = st.position;
    document.getElementById('modeBadge').className = 'pill ' + (cfg.dry_run ? 'dry' : 'live');
    document.getElementById('modeBadge').textContent = cfg.dry_run ? 'DRY RUN' : 'LIVE';
    const pnl = Number(sum.realized_pnl_usdt || 0);
    document.getElementById('pnl').innerHTML = `<span class="${pnl>=0?'good':'bad'}">${pnl.toFixed(4)} USDT</span>`;
    document.getElementById('winrate').textContent = Number(sum.win_rate_pct||0).toFixed(2) + '%';
    document.getElementById('wlmeta').textContent = `Wins ${sum.wins||0} / Losses ${sum.losses||0}`;
    document.getElementById('sells').textContent = sum.sell_trades || 0;
    document.getElementById('avgpnl').textContent = `Avg PnL: ${Number(sum.avg_pnl_usdt||0).toFixed(4)} USDT`;
    document.getElementById('pos').innerHTML = pos ? '<span class="pill warn">OPEN</span>' : '<span class="pill ok">NONE</span>';
    document.getElementById('posmeta').textContent = pos ? (pos.symbol || cfg.symbol || '-') : 'No open position';
    document.getElementById('spent').textContent = Number(st.spent_today_usdt||0).toFixed(2) + ' USDT';
    document.getElementById('reserve').textContent = `Reserve: ${Number(cfg.min_usdt_reserve||0).toFixed(2)} / Max daily: ${Number(cfg.max_daily_spend_usdt||0).toFixed(2)}`;
    document.getElementById('symbol').textContent = (cfg.symbol||'-');
    document.getElementById('cfgmeta').textContent = `${cfg.strategy_mode||'-'} • ${cfg.signal_interval||'-'}${cfg.use_confirmation?(' + '+(cfg.confirm_interval||'')) : ''} • SL ${cfg.stop_loss_pct}% / TP ${cfg.take_profit_pct}% / Trail ${cfg.trailing_stop_pct}%`;

    document.getElementById('posState').innerHTML = pos ? '<span class="pill warn">OPEN</span>' : '<span class="pill neutral">FLAT</span>';
    document.getElementById('entry').textContent = pos ? fmt(pos.entry_price, 4) : '-';
    document.getElementById('qty').textContent = pos ? fmt(pos.qty, 8) : '-';
    document.getElementById('peak').textContent = pos ? fmt(pos.peak_price, 4) : '-';
    document.getElementById('exits').textContent = pos ? `${pos.stop_loss_pct}% / ${pos.take_profit_pct}% / ${pos.trailing_stop_pct}%` : `${cfg.stop_loss_pct}% / ${cfg.take_profit_pct}% / ${cfg.trailing_stop_pct}%`;
    document.getElementById('lastbuy').textContent = st.last_buy_price ? `${fmt(st.last_buy_price,4)} (${st.last_buy_at||''})` : '-';

    if(data.live){
      const live = data.live;
      if(live.ok){
        document.getElementById('price').textContent = fmt(live.price, 4) + ' USDT';
        const sig = live.signal || '-';
        document.getElementById('signal').innerHTML = sig==='BUY' ? '<span class="pill ok">BUY</span>' : '<span class="pill neutral">WAIT</span>';
        document.getElementById('rsi').textContent = fmt(live.rsi_14,2);
        document.getElementById('trend').textContent = live.trend || '-';
        document.getElementById('emas').textContent = `${fmt(live.ema_20,4)} / ${fmt(live.ema_50,4)}`;
        document.getElementById('confirm').textContent = live.confirm_interval ? `${live.confirm_interval}: ${live.confirm_signal||'-'}` : 'off';
        const reasons = (live.reasons||[]).map(r=>`<li>${esc(r)}</li>`).join('');
        document.getElementById('reasons').innerHTML = reasons || '<li>No reasons returned.</li>';
      } else {
        document.getElementById('signal').innerHTML = '<span class="pill live">SCAN ERROR</span>';
        document.getElementById('reasons').innerHTML = `<li>${esc(live.error||'Unknown error')}</li>`;
      }
    }

    const rows = (data.recent_trades || []).map(r => `
      <tr>
        <td class="mono">${esc(r.timestamp_utc||'')}</td>
        <td>${esc(r.action||'')}</td>
        <td class="mono">${esc(r.price||'')}</td>
        <td class="mono">${esc(r.quote_amount_usdt||'')}</td>
        <td class="mono">${esc(r.quantity_base||'')}</td>
        <td>${esc(r.status||'')}</td>
        <td>${esc(r.reason||'')}</td>
      </tr>`).join('');
    document.getElementById('rows').innerHTML = rows || '<tr><td colspan="7" class="empty">No journal events yet. Run <code>python3 bot.py</code> (DRY_RUN) to generate events.</td></tr>';
    document.getElementById('lastUpdated').textContent = 'Last updated: ' + (data.server_time_utc || '') + (withScan ? ' (live scan included)' : '');
  } catch(e){
    document.getElementById('lastUpdated').textContent = 'Error loading dashboard: ' + e;
  } finally {
    btn.disabled=false; btn.textContent='Refresh + Scan';
  }
}
loadStatus(false);
setInterval(()=>loadStatus(false), 15000);
</script>
</body>
</html>
"""


def _read_frontend_index():
    here = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(here, "frontend", "index.html")
    if os.path.exists(p):
        with open(p, "r", encoding="utf-8") as f:
            return f.read()
    return HTML


def _update_proposal(action: str, proposal_id: str = ""):
    state = load_state()
    p = state.get("pending_proposal")
    if not p or not isinstance(p, dict):
        return {"ok": False, "error": "No pending proposal"}
    if proposal_id and p.get("id") != proposal_id:
        return {"ok": False, "error": "Proposal ID mismatch"}
    status = p.get("status")
    if status != "PENDING":
        return {"ok": False, "error": f"Proposal is not pending (status={status})"}
    # expiry check
    try:
        exp = datetime.strptime(p.get("expires_at_utc",""), "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) >= exp:
            p["status"] = "EXPIRED"
            state["pending_proposal"] = p
            save_state(state)
            return {"ok": False, "error": "Proposal expired"}
    except Exception:
        pass
    if action == "approve":
        p["status"] = "APPROVED"
        p["approved_at_utc"] = _now()
    elif action == "reject":
        p["status"] = "REJECTED"
        p["rejected_at_utc"] = _now()
    else:
        return {"ok": False, "error": "Unknown action"}
    state["pending_proposal"] = p
    save_state(state)
    return {"ok": True, "proposal": p}


def _set_paused(paused: bool):
    state = load_state()
    state["paused"] = bool(paused)
    state["paused_updated_at_utc"] = _now()
    save_state(state)
    return {"ok": True, "paused": state["paused"]}


def _create_manual_proposal():
    from binance_client import BinanceClient
    from scanner import scan_with_confirmation
    from risk import check_risk
    cfg = load_config()
    state = load_state()
    pending = state.get("pending_proposal")
    if pending and isinstance(pending, dict) and pending.get("status") in {"PENDING", "APPROVED"}:
        return {"ok": False, "error": "A proposal is already pending/approved"}
    client = BinanceClient(cfg.api_key or "public", cfg.api_secret or "public", cfg.base_url)
    confirm = cfg.confirm_interval if cfg.use_confirmation else None
    result = scan_with_confirmation(client, cfg.symbol, cfg.signal_interval, confirm)
    price = float(result.price)
    now = datetime.now(timezone.utc)
    exp = now.timestamp() + (cfg.proposal_expires_minutes * 60)
    position = state.get("position")
    if position and position.get("symbol") == cfg.symbol:
        # propose sell if signal says sell or manual request; use exit-style proposal
        reason = f"Manual proposal from dashboard | signal={result.signal} score={result.score} rsi={result.rsi_14} trend={result.trend}"
        qty = float(position.get("qty", 0))
        prop = {"id": f"PROP-{int(now.timestamp())}-SELL", "created_at_utc": _now(), "expires_at_utc": datetime.fromtimestamp(exp,tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'), "status":"PENDING","side":"SELL","symbol":cfg.symbol,"price":price,"quote_amount_usdt":qty*price,"qty":qty,"reason":reason,"stop_loss_pct":cfg.stop_loss_pct,"take_profit_pct":cfg.take_profit_pct,"trailing_stop_pct":cfg.trailing_stop_pct}
    else:
        # buy proposal only if signal says BUY and risk ok
        if result.signal != "BUY":
            return {"ok": False, "error": f"No BUY signal now (signal={result.signal}, score={result.score}, rsi={result.rsi_14}). Proposal not created."}
        # risk check (best-effort, balance unknown on dashboard; use 0? better fetch public and skip balance check by passing large balance not possible)
        # For manual propose we still require signal; balance/risk will be rechecked by bot on execution.
        reason = f"Manual proposal from dashboard | signal={result.signal} score={result.score} rsi={result.rsi_14} trend={result.trend}"
        if result.reasons:
            reason += " | " + result.reasons[-1]
        prop = {"id": f"PROP-{int(now.timestamp())}-BUY", "created_at_utc": _now(), "expires_at_utc": datetime.fromtimestamp(exp,tz=timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC'), "status":"PENDING","side":"BUY","symbol":cfg.symbol,"price":price,"quote_amount_usdt":cfg.buy_amount_usdt,"qty":(cfg.buy_amount_usdt/price if price>0 else 0),"reason":reason,"stop_loss_pct":cfg.stop_loss_pct,"take_profit_pct":cfg.take_profit_pct,"trailing_stop_pct":cfg.trailing_stop_pct}
    state["pending_proposal"] = prop
    save_state(state)
    return {"ok": True, "proposal": prop}


class Handler(BaseHTTPRequestHandler):
    def _cors(self):
        # Allow Vercel/frontend origin to call VPS backend API.
        origin = os.getenv("CORS_ALLOW_ORIGIN", "*")
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        try:
            length = int(self.headers.get("Content-Length", "0") or "0")
        except Exception:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b"{}"
        if not raw:
            return {}
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/" or path == "/index.html":
            return self._send(200, _read_frontend_index().encode("utf-8"), "text/html; charset=utf-8")
        if path == "/api/health":
            return self._send(200, json.dumps({"ok": True, "time_utc": _now()}).encode("utf-8"))
        if path == "/api/status":
            scan = "scan=1" in (parsed.query or "")
            try:
                payload = get_status(include_live=scan)
                return self._send(200, json.dumps(payload).encode("utf-8"))
            except Exception as e:
                return self._send(500, json.dumps({"ok": False, "error": str(e)}).encode("utf-8"))
        return self._send(404, b'{"ok":false,"error":"not found"}')

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
        except Exception:
            body = {}
        if path == "/api/proposal/approve":
            result = _update_proposal("approve", proposal_id=str(body.get("id","")))
            return self._send(200 if result.get("ok") else 400, json.dumps(result).encode("utf-8"))
        if path == "/api/proposal/reject":
            result = _update_proposal("reject", proposal_id=str(body.get("id","")))
            return self._send(200 if result.get("ok") else 400, json.dumps(result).encode("utf-8"))
        if path == "/api/bot/pause":
            result = _set_paused(True)
            return self._send(200, json.dumps(result).encode("utf-8"))
        if path == "/api/bot/resume":
            result = _set_paused(False)
            return self._send(200, json.dumps(result).encode("utf-8"))
        if path == "/api/proposal/create":
            try:
                result = _create_manual_proposal()
            except Exception as e:
                result = {"ok": False, "error": str(e)}
            return self._send(200 if result.get("ok") else 400, json.dumps(result).encode("utf-8"))
        return self._send(404, b'{"ok":false,"error":"not found"}')

    def log_message(self, format, *args):
        return


def main():
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8000"))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Dashboard running at http://{host}:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
