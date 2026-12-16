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
  <meta name="theme-color" content="#000000"/>
  <meta name="color-scheme" content="dark"/>
  <link rel="icon" href="/favicon.svg" type="image/svg+xml"/>
  <title>AI Binance Bot Dashboard</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Archivo+Black&family=Space+Mono:wght@400;700&family=Work+Sans:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    /* ============================================================
       RAWBLOCK / BLACK — design system applied to the bot dashboard
       Source: https://designmd.ai/chef/rawblock (local: .design/DESIGN.md)
       Rules: no radius, no shadows, no gradients, no blur.
       Hierarchy comes from border weight (1px / 3px / 5px) and inversion.
       ============================================================ */
    :root{
      --ink:#000000;
      --paper:#FFFFFF;
      --blue:#0000FF;      /* links / info only */
      --green:#008000;     /* success */
      --orange:#FFA500;    /* warning */
      --red:#FF0000;       /* error */
      --muted:#BFBFBF;     /* content-secondary on black */
      --muted-2:#8C8C8C;   /* content-tertiary on black */

      --font-display:'Archivo Black','Arial Black',Impact,sans-serif;
      --font-body:'Work Sans',Arial,Helvetica,sans-serif;
      --font-mono:'Space Mono',ui-monospace,'Courier New',monospace;
    }

    *{box-sizing:border-box}
    html,body{margin:0;padding:0}
    body{
      background:var(--ink);
      color:var(--paper);
      font-family:var(--font-body);
      font-size:16px;
      line-height:1.5;
      -webkit-font-smoothing:antialiased;
      text-rendering:optimizeLegibility;
      overflow-x:hidden;
    }
    h1,h2,h3,p{margin:0}
    button{font:inherit}
    a{color:var(--paper);text-decoration:underline;text-underline-offset:3px}
    a:hover{background:var(--paper);color:var(--blue);text-decoration:none}
    :focus-visible{outline:3px solid var(--paper);outline-offset:3px}
    ::selection{background:var(--paper);color:var(--ink)}

    .wrap{
      max-width:1400px;
      margin:0 auto;
      padding:40px 40px 64px;
    }

    /* ---------- Masthead ---------- */
    .masthead{
      display:grid;
      grid-template-columns:minmax(0,1fr) auto;
      gap:32px 40px;
      align-items:end;
    }
    .brand{display:flex;align-items:flex-start;gap:18px;min-width:0}
    .monogram{
      flex:0 0 auto;
      width:60px;height:60px;
      display:grid;place-items:center;
      background:var(--paper);color:var(--ink);
      border:3px solid var(--paper);
      font-family:var(--font-display);
      font-size:22px;line-height:1;
      letter-spacing:-0.02em;
      user-select:none;
    }
    .brand-text{min-width:0}
    .eyebrow{
      font-family:var(--font-mono);
      font-size:11px;
      letter-spacing:.14em;
      text-transform:uppercase;
      color:var(--muted);
      margin-bottom:10px;
    }
    h1{
      font-family:var(--font-display);
      font-weight:400;
      font-size:clamp(40px,5.6vw,64px);
      line-height:.98;
      letter-spacing:-0.01em;
      text-transform:uppercase;
      overflow-wrap:anywhere;
    }
    .sub{
      margin-top:12px;
      max-width:620px;
      color:var(--muted);
      font-size:14px;
      line-height:1.55;
    }

    .controls{
      display:flex;
      flex-direction:column;
      align-items:flex-end;
      gap:14px;
    }
    .badges{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}
    .actions{display:flex;gap:8px;flex-wrap:wrap;justify-content:flex-end}

    /* ---------- Pills / status chips (2px border, square, uppercase, tracked) ---------- */
    .pill{
      display:inline-flex;
      align-items:center;
      gap:8px;
      padding:4px 10px;
      border:2px solid var(--paper);
      background:var(--ink);
      color:var(--paper);
      font-family:var(--font-body);
      font-size:11px;
      font-weight:700;
      line-height:1.25;
      letter-spacing:1px;
      text-transform:uppercase;
      white-space:nowrap;
    }
    .pill.ok{color:var(--green);border-color:var(--green)}
    .pill.warn{color:var(--orange);border-color:var(--orange)}
    .pill.bad{color:var(--red);border-color:var(--red)}
    .pill.neutral{color:var(--paper);border-color:var(--paper)}
    .pill.dry{color:var(--orange);border-color:var(--orange)}
    .pill.live{color:var(--red);border-color:var(--red)}
    .pill.paused{background:var(--paper);color:var(--ink);border-color:var(--paper)}
    .pill.blue{color:var(--paper);border-color:var(--blue)}
    .live-sq{
      display:inline-block;
      width:8px;height:8px;
      background:currentColor;
      flex:0 0 auto;
      animation:blink 1.6s steps(1) infinite;
    }
    @keyframes blink{50%{opacity:0}}

    /* ---------- Buttons (3px border, square, uppercase, tracked, full inversion) ---------- */
    .btn{
      display:inline-flex;
      align-items:center;
      justify-content:center;
      padding:11px 18px;
      background:var(--paper);
      color:var(--ink);
      border:3px solid var(--paper);
      border-radius:0;
      font-family:var(--font-body);
      font-size:13px;
      font-weight:700;
      line-height:1.2;
      letter-spacing:2px;
      text-transform:uppercase;
      white-space:nowrap;
      cursor:pointer;
      transition:background-color .1s linear,color .1s linear,border-color .1s linear;
    }
    .btn:hover{background:var(--ink);color:var(--paper);border-color:var(--paper)}
    .btn:active{border-width:5px;padding:9px 16px}
    .btn.secondary{background:var(--ink);color:var(--paper);border-color:var(--paper)}
    .btn.secondary:hover{background:var(--paper);color:var(--ink);border-color:var(--paper)}
    .btn[disabled],
    .btn[disabled]:hover{
      background:var(--ink);
      color:var(--muted-2);
      border-color:var(--muted-2);
      cursor:not-allowed;
      border-width:3px;
      padding:11px 18px;
    }

    /* ---------- Status bar ---------- */
    .statusbar{
      display:flex;
      align-items:center;
      justify-content:space-between;
      flex-wrap:wrap;
      gap:8px 24px;
      margin:32px 0 24px;
      padding:10px 14px;
      border:3px solid var(--paper);
      background:var(--ink);
      font-family:var(--font-mono);
      font-size:12px;
      line-height:1.45;
    }
    .statusline{color:var(--paper);min-width:0;overflow-wrap:anywhere}
    .scan-indicator{
      display:none;
      align-items:center;
      gap:8px;
      color:var(--orange);
      font-weight:700;
      text-transform:uppercase;
      letter-spacing:.06em;
      white-space:nowrap;
    }
    .scanning .scan-indicator{display:inline-flex}
    .scan-sq{
      display:inline-block;
      width:10px;height:10px;
      background:var(--orange);
      flex:0 0 auto;
      animation:blink .8s steps(1) infinite;
    }

    /* ---------- Cards / panels ---------- */
    .card{
      background:var(--ink);
      color:var(--paper);
      border:3px solid var(--paper);
      padding:24px;
      border-radius:0;
    }
    .panel-title{
      display:block;
      font-family:var(--font-display);
      font-weight:400;
      font-size:16px;
      line-height:1.2;
      letter-spacing:.02em;
      text-transform:uppercase;
      margin:0 0 18px;
      padding-bottom:12px;
      border-bottom:3px solid var(--paper);
    }

    /* ---------- KPI grid ---------- */
    .kpi-grid{
      display:grid;
      grid-template-columns:repeat(6,minmax(0,1fr));
      gap:16px;
      margin-bottom:16px;
    }
    .kpi{
      display:flex;
      flex-direction:column;
      align-items:flex-start;
      padding:18px 20px;
      min-width:0;
    }
    .kpi-pnl{
      grid-column:span 2;
      border-width:5px;
      padding:17px 21px;
    }
    .kpi .label{
      font-family:var(--font-mono);
      font-size:11px;
      font-weight:400;
      line-height:1.4;
      letter-spacing:.1em;
      text-transform:uppercase;
      color:var(--muted);
    }
    .kpi .value{
      margin-top:14px;
      font-family:var(--font-mono);
      font-size:26px;
      font-weight:700;
      line-height:1.05;
      letter-spacing:-0.02em;
      overflow-wrap:anywhere;
      color:inherit;
    }
    .kpi-pnl .value{font-size:clamp(28px,3.2vw,38px)}
    .kpi .value .unit{font-size:13px;letter-spacing:0}
    .kpi .value#symbol{font-size:24px}
    .kpi .meta{
      margin-top:10px;
      font-size:12px;
      line-height:1.5;
      color:var(--muted);
    }
    .good{color:var(--green)}
    .bad{color:var(--red)}
    .warn{color:var(--orange)}

    .kpi.config{
      grid-column:1 / -1;
      flex-direction:row;
      align-items:center;
      flex-wrap:wrap;
      gap:10px 24px;
      padding:16px 20px;
    }
    .kpi.config .value{margin-top:0;font-size:24px}
    .kpi.config .meta{
      margin:0 0 0 auto;
      text-align:right;
      font-family:var(--font-mono);
      font-size:12px;
      line-height:1.6;
    }

    /* ---------- Main panels ---------- */
    .main{
      display:grid;
      grid-template-columns:minmax(0,1.3fr) minmax(0,.9fr);
      gap:16px;
      align-items:start;
      margin-bottom:16px;
    }
    .panel.signal-panel{border-width:5px;padding:24px 26px}
    .panel.position-panel{padding:24px}

    .signal-head{
      display:grid;
      grid-template-columns:minmax(0,1.5fr) minmax(150px,.5fr);
      gap:16px;
      margin-bottom:16px;
    }
    .signal-cell{
      border:3px solid var(--paper);
      padding:14px 16px;
      min-width:0;
    }
    .signal-cell .k{
      font-family:var(--font-mono);
      font-size:11px;
      letter-spacing:.1em;
      text-transform:uppercase;
      color:var(--muted);
      margin-bottom:10px;
      line-height:1.4;
    }
    .price-val{
      font-family:var(--font-mono);
      font-weight:700;
      font-size:clamp(22px,2.5vw,32px);
      line-height:1.1;
      letter-spacing:-0.02em;
      overflow-wrap:anywhere;
    }
    .signal-val{
      font-family:var(--font-display);
      font-size:18px;
      line-height:1.2;
      text-transform:uppercase;
      overflow-wrap:anywhere;
    }
    .signal-val .pill{
      font-family:var(--font-display);
      font-weight:400;
      font-size:20px;
      line-height:1.1;
      padding:7px 12px;
      border-width:3px;
      letter-spacing:.04em;
    }

    /* RSI block: raw rectangular meter, flat fill, no gradient */
    .rsi-block{
      border:1px solid var(--paper);
      padding:14px 16px 12px;
      margin-bottom:16px;
    }
    .rsi-top{
      display:flex;
      align-items:flex-end;
      justify-content:space-between;
      flex-wrap:wrap;
      gap:10px 16px;
    }
    .rsi-label{
      font-family:var(--font-mono);
      font-size:11px;
      letter-spacing:.1em;
      text-transform:uppercase;
      color:var(--muted);
    }
    .rsi-right{display:flex;align-items:baseline;flex-wrap:wrap;gap:8px 14px}
    .rsi-val{
      font-family:var(--font-mono);
      font-size:40px;
      font-weight:700;
      line-height:1;
      letter-spacing:-0.03em;
    }
    .rsi-zone{
      font-family:var(--font-mono);
      font-size:11px;
      font-weight:700;
      line-height:1.2;
      letter-spacing:.06em;
      text-transform:uppercase;
      color:var(--muted);
      border:2px solid currentColor;
      padding:3px 8px;
      white-space:nowrap;
    }
    .meter{
      height:18px;
      margin-top:14px;
      border:3px solid var(--paper);
      background:var(--ink);
      overflow:hidden;
    }
    .meter-fill{
      height:100%;
      width:100%;
      background:var(--paper);
      transform:scaleX(0);
      transform-origin:left center;
      transition:transform .4s cubic-bezier(.2,.9,.2,1);
    }
    .meter-fill.hot{background:var(--orange)}
    .meter-fill.cool{background:var(--blue)}
    .meter-ticks{
      display:flex;
      justify-content:space-between;
      gap:8px;
      margin-top:8px;
      font-family:var(--font-mono);
      font-size:10px;
      line-height:1.4;
      letter-spacing:.06em;
      text-transform:uppercase;
      color:var(--muted);
    }
    .rsi-foot{
      display:flex;
      justify-content:space-between;
      gap:12px;
      margin-top:6px;
      font-family:var(--font-mono);
      font-size:11px;
      line-height:1.4;
      letter-spacing:.06em;
      text-transform:uppercase;
      color:var(--muted);
    }
    .rsi-foot b{color:var(--paper);font-weight:700}

    .state-grid{
      display:grid;
      grid-template-columns:repeat(2,minmax(0,1fr));
      gap:10px;
    }
    .span2{grid-column:span 2}
    .kv{
      background:var(--ink);
      border:1px solid var(--paper);
      padding:10px 12px;
      min-width:0;
    }
    .kv .k{
      font-family:var(--font-mono);
      font-size:11px;
      line-height:1.3;
      letter-spacing:.08em;
      text-transform:uppercase;
      color:var(--muted);
      margin-bottom:6px;
    }
    .kv .v{
      font-family:var(--font-body);
      font-size:15px;
      font-weight:600;
      line-height:1.45;
      word-break:break-word;
    }
    .kv .v.mono,
    .mono{
      font-family:var(--font-mono);
      font-variant-numeric:tabular-nums;
    }
    .kv .v.mono{font-size:14px;font-weight:400}

    .reasons-block{margin-top:16px}
    .reasons-block .k{
      font-family:var(--font-mono);
      font-size:11px;
      letter-spacing:.08em;
      text-transform:uppercase;
      color:var(--muted);
      margin-bottom:6px;
    }
    .reasons{
      margin:0;
      padding-left:22px;
      color:#E6E6E6;
      font-size:14px;
      line-height:1.6;
    }
    .reasons li{margin:6px 0;padding-left:2px}
    .reasons li::marker{color:var(--paper)}

    /* Inverted safety block (RawBlock surface-inverted) */
    .safety{
      margin-top:16px;
      padding:14px 16px;
      background:var(--paper);
      color:var(--ink);
      border:3px solid var(--paper);
    }
    .safety .k{
      font-family:var(--font-mono);
      font-size:11px;
      font-weight:700;
      letter-spacing:.1em;
      text-transform:uppercase;
      margin-bottom:10px;
    }
    .safety-list{display:flex;flex-wrap:wrap;gap:8px}
    .safety-list span{
      background:var(--ink);
      color:var(--paper);
      font-family:var(--font-mono);
      font-size:11px;
      font-weight:700;
      line-height:1.4;
      letter-spacing:.04em;
      text-transform:uppercase;
      padding:3px 8px;
    }
    .safety p{
      margin-top:12px;
      font-size:13px;
      font-weight:500;
      line-height:1.5;
    }

    /* ---------- Proposal ---------- */
    .proposal{
      display:none;
      border-width:5px;
      margin-bottom:16px;
      padding:22px 26px;
    }
    .proposal-body{
      display:flex;
      justify-content:space-between;
      align-items:flex-start;
      flex-wrap:wrap;
      gap:16px 24px;
    }
    .proposal-main{flex:1 1 420px;min-width:0}
    .proposal-tags{
      display:flex;
      align-items:center;
      flex-wrap:wrap;
      gap:8px 10px;
      margin-bottom:12px;
    }
    .proposal-id{
      font-size:12px;
      color:var(--muted);
      margin-left:4px;
      overflow-wrap:anywhere;
    }
    .kv .v.reason{
      font-family:var(--font-body);
      font-size:13px;
      font-weight:500;
      line-height:1.6;
      color:#E6E6E6;
    }
    .proposal-actions{
      display:flex;
      gap:8px;
      flex-wrap:wrap;
      align-items:center;
    }
    .proposal-msg{
      margin-top:12px;
      font-family:var(--font-mono);
      font-size:12px;
      line-height:1.5;
      color:var(--muted);
      overflow-wrap:anywhere;
    }

    /* ---------- Journal table ---------- */
    .journal{padding:24px}
    .table-wrap{overflow-x:auto;margin-top:2px}
    table{
      width:100%;
      min-width:860px;
      border-collapse:collapse;
      font-size:13px;
    }
    thead th{
      background:var(--paper);
      color:var(--ink);
      padding:10px 12px;
      text-align:left;
      vertical-align:bottom;
      font-family:var(--font-mono);
      font-size:11px;
      font-weight:700;
      line-height:1.4;
      letter-spacing:.08em;
      text-transform:uppercase;
      white-space:nowrap;
    }
    tbody td{
      padding:11px 12px;
      border-bottom:1px solid #595959;
      text-align:left;
      vertical-align:top;
      color:var(--paper);
      transition:background-color .08s linear,color .08s linear;
      overflow-wrap:anywhere;
    }
    tbody tr:last-child td{border-bottom:3px solid var(--paper)}
    tbody tr:hover td{background:var(--paper);color:var(--ink)}
    tbody tr:hover td .pill{background:var(--ink);color:var(--paper);border-color:var(--paper)}
    tbody tr:hover td .pill.ok{color:var(--green);border-color:var(--green)}
    tbody tr:hover td .pill.warn{color:var(--orange);border-color:var(--orange)}
    tbody tr:hover td .pill.bad{color:var(--red);border-color:var(--red)}
    tbody tr:hover td.empty{background:var(--ink);color:var(--muted)}
    tbody td.mono{font-family:var(--font-mono);font-size:12px;font-weight:400}
    .empty{color:var(--muted);padding:20px 12px}
    .footer{
      display:flex;
      justify-content:space-between;
      flex-wrap:wrap;
      gap:10px 24px;
      margin-top:16px;
      padding-top:12px;
      border-top:3px solid var(--paper);
      font-size:12px;
      line-height:1.5;
      color:var(--muted);
    }
    .footer code{
      font-family:var(--font-mono);
      font-size:11px;
      background:var(--ink);
      border:1px solid var(--paper);
      padding:1px 6px;
      color:var(--paper);
      white-space:nowrap;
    }
    #footerTime{font-family:var(--font-mono);font-size:11px}

    /* ---------- Toasts: square black blocks, 3px border, 10px status bar ---------- */
    .toast-wrap{
      position:fixed;
      top:16px;
      right:16px;
      z-index:9999;
      width:min(420px,calc(100vw - 32px));
      display:flex;
      flex-direction:column;
      gap:12px;
      pointer-events:none;
    }
    .toast{
      pointer-events:auto;
      position:relative;
      display:flex;
      align-items:flex-start;
      gap:12px;
      padding:14px 14px 16px 16px;
      background:var(--ink);
      color:var(--paper);
      border:3px solid var(--paper);
      border-left-width:10px;
      border-left-color:var(--paper);
      animation:toastIn .12s linear;
    }
    .toast.success{border-left-color:var(--green)}
    .toast.error{border-left-color:var(--red)}
    .toast.info{border-left-color:var(--blue)}
    .toast.out{animation:toastOut .14s linear forwards}
    @keyframes toastIn{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:translateY(0)}}
    @keyframes toastOut{from{opacity:1}to{opacity:0}}
    .toast-body{flex:1;min-width:0}
    .toast-type{
      font-family:var(--font-display);
      font-size:11px;
      line-height:1.2;
      letter-spacing:.06em;
      text-transform:uppercase;
      color:var(--paper);
      margin-bottom:6px;
    }
    .toast.success .toast-type{color:var(--green)}
    .toast.error .toast-type{color:var(--red)}
    .toast.info .toast-type{color:var(--paper)}
    .toast-title{
      font-family:var(--font-body);
      font-size:14px;
      font-weight:700;
      line-height:1.35;
      margin-bottom:3px;
    }
    .toast-msg{
      font-family:var(--font-body);
      font-size:13px;
      line-height:1.5;
      color:var(--muted);
      overflow-wrap:anywhere;
    }
    .toast-close{
      flex:0 0 auto;
      width:32px;height:32px;
      display:grid;place-items:center;
      padding:0;
      background:var(--ink);
      color:var(--paper);
      border:1px solid var(--paper);
      font-family:var(--font-mono);
      font-size:14px;
      line-height:1;
      cursor:pointer;
    }
    .toast-close:hover{background:var(--paper);color:var(--ink)}
    .toast-bar{
      position:absolute;
      left:0;right:0;bottom:0;
      height:3px;
      background:#333333;
    }
    .toast-bar > span{
      display:block;
      width:100%;height:100%;
      background:var(--paper);
      transform-origin:left center;
      animation:toastBar linear forwards;
    }
    @keyframes toastBar{from{transform:scaleX(1)}to{transform:scaleX(0)}}

    /* ---------- Responsive ---------- */
    @media (max-width:1180px){
      .kpi-grid{grid-template-columns:repeat(4,minmax(0,1fr))}
      .kpi-pnl{grid-column:span 2}
      .kpi.open-card,.kpi.spent-card{grid-column:span 2}
      .kpi.config{grid-column:1 / -1}
      .main{grid-template-columns:1fr}
    }
    @media (max-width:1000px){
      .masthead{grid-template-columns:1fr;align-items:start}
      .controls{align-items:flex-start}
      .badges,.actions{justify-content:flex-start}
    }
    @media (max-width:760px){
      .wrap{padding:28px 20px 48px}
      .kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
      .kpi-pnl{grid-column:1 / -1}
      .kpi.open-card,.kpi.spent-card{grid-column:span 1}
      .kpi.config{grid-column:1 / -1}
      .kpi.config .meta{margin-left:0;text-align:left;flex-basis:100%}
      .card,.panel.signal-panel,.panel.position-panel,.journal,.proposal{padding:18px}
      .signal-head{grid-template-columns:1fr}
      .monogram{width:48px;height:48px;font-size:18px}
    }
    @media (max-width:520px){
      .wrap{padding:20px 14px 40px}
      .kpi-grid{grid-template-columns:1fr}
      .kpi-pnl,.kpi.open-card,.kpi.spent-card,.kpi.config{grid-column:1 / -1}
      .state-grid{grid-template-columns:1fr}
      .span2{grid-column:auto}
      .rsi-val{font-size:32px}
      .actions{width:100%}
      .actions .btn{flex:1 1 auto}
      .statusbar{font-size:11px}
    }
    /* ---------- Password gate (client-side only) ---------- */
    [hidden]{display:none !important}
    .gate{
      min-height:100vh;
      display:grid;
      place-items:center;
      padding:40px 24px;
      background:var(--ink);
    }
    .gate-card{
      width:min(540px,100%);
      background:var(--ink);
      color:var(--paper);
      border:5px solid var(--paper);
      padding:32px 28px 26px;
    }
    .gate-head{display:flex;align-items:flex-start;gap:16px;margin-bottom:22px}
    .gate-head .eyebrow{margin-bottom:8px}
    .gate h1{
      font-family:var(--font-display);
      font-weight:400;
      font-size:clamp(40px,8vw,54px);
      line-height:.98;
      letter-spacing:-0.01em;
      text-transform:uppercase;
    }
    .gate-copy{
      margin:0 0 20px;
      color:#E6E6E6;
      font-size:14px;
      line-height:1.55;
    }
    .gate-form{
      display:flex;
      flex-direction:column;
      gap:10px;
      border-top:3px solid var(--paper);
      padding-top:20px;
    }
    .gate-label{
      font-family:var(--font-display);
      font-size:14px;
      font-weight:400;
      line-height:1.3;
      letter-spacing:.02em;
      text-transform:uppercase;
    }
    .gate-input{
      width:100%;
      background:var(--ink);
      color:var(--paper);
      border:3px solid var(--paper);
      border-radius:0;
      padding:11px 13px;
      font-family:var(--font-mono);
      font-size:16px;
      line-height:1.4;
      outline:none;
      appearance:none;
    }
    .gate-input::placeholder{color:var(--muted-2);font-family:var(--font-mono);font-size:13px}
    .gate-input:focus{border-width:5px;padding:9px 11px;outline:none}
    .gate-error{
      min-height:18px;
      font-family:var(--font-mono);
      font-size:12px;
      font-weight:700;
      line-height:1.5;
      letter-spacing:.04em;
      text-transform:uppercase;
      color:var(--red);
    }
    .gate-submit{width:100%;padding:13px 18px}
    .gate-submit:active{padding:11px 16px}
    .gate-hint{font-size:12px;line-height:1.5;color:var(--muted)}
    .gate-meta{
      display:flex;
      justify-content:space-between;
      gap:8px 16px;
      flex-wrap:wrap;
      margin-top:18px;
      padding-top:14px;
      border-top:1px solid var(--paper);
      font-family:var(--font-mono);
      font-size:10px;
      line-height:1.4;
      letter-spacing:.08em;
      text-transform:uppercase;
      color:var(--muted);
    }
    @media (max-width:520px){
      .gate{padding:20px 14px}
      .gate-card{padding:22px 18px 20px}
      .gate-head{gap:12px}
      .gate-head .monogram{width:44px;height:44px;font-size:17px}
    }

    @media (prefers-reduced-motion: reduce){
      *,*::before,*::after{animation:none !important;transition:none !important;scroll-behavior:auto !important}
    }
  </style>
</head>
<body>
  <main class="gate" id="gate" role="dialog" aria-modal="true" aria-labelledby="gateTitle">
    <div class="gate-card" id="gateCard">
      <div class="gate-head">
        <div class="monogram" aria-hidden="true">AB</div>
        <div>
          <div class="eyebrow">AI / Spot Trading / Dashboard</div>
          <h1 id="gateTitle">Locked</h1>
        </div>
      </div>
      <p class="gate-copy">This dashboard controls a live trading bot. Enter the access password to continue.</p>
      <form class="gate-form" id="gateForm" autocomplete="off">
        <label class="gate-label" for="gatePassword">Password</label>
        <input class="gate-input" id="gatePassword" name="password" type="password" autocomplete="current-password" spellcheck="false" autocapitalize="off" required aria-describedby="gateError" placeholder="Enter access password"/>
        <div class="gate-error" id="gateError" role="alert" aria-live="assertive"></div>
        <button type="submit" class="btn gate-submit">Unlock Dashboard</button>
        <div class="gate-hint">Session-only access. The lock resets when this tab is closed.</div>
      </form>
      <div class="gate-meta">
        <span>Spot only / No withdrawals</span>
        <span>RawBlock / Black</span>
      </div>
    </div>
  </main>

  <div class="toast-wrap" id="toastWrap" aria-live="polite" aria-atomic="true"></div>

  <div class="wrap" id="app" hidden>
    <header class="masthead">
      <div class="brand">
        <div class="monogram" aria-hidden="true">AB</div>
        <div class="brand-text">
          <div class="eyebrow">AI / Spot Trading / Dashboard</div>
          <h1>Binance Bot</h1>
          <p class="sub">Live Spot bot monitoring — state, signals and trade journal. No API secrets shown.</p>
        </div>
      </div>
      <div class="controls">
        <div class="badges">
          <span class="pill ok live-badge"><span class="live-sq"></span>LIVE CONNECTION</span>
          <span id="modeBadge" class="pill dry">DRY RUN</span>
          <span id="pausedBadge" class="pill paused" style="display:none">PAUSED</span>
        </div>
        <div class="actions">
          <button type="button" class="btn secondary" id="pauseBtn" onclick="togglePause()">Pause Bot</button>
          <button type="button" class="btn secondary" id="proposeBtn" onclick="createProposal()">Propose Now</button>
          <button type="button" class="btn secondary" id="scanBtn" onclick="loadStatus(true)">Refresh + Scan</button>
          <button type="button" class="btn" id="refreshBtn" onclick="loadStatus(false)">Refresh</button>
        </div>
      </div>
    </header>

    <div class="statusbar">
      <span class="scan-indicator" id="scanIndicator"><span class="scan-sq"></span>Scanning market...</span>
      <span class="statusline" id="lastUpdated" role="status" aria-live="polite">Connecting to bot API...</span>
    </div>

    <section id="proposalCard" class="card proposal" aria-label="Trade proposal">
      <h2 class="panel-title">Trade Proposal / Action Required</h2>
      <div class="proposal-body">
        <div class="proposal-main">
          <div class="proposal-tags">
            <span id="proposalSide" class="pill neutral">—</span>
            <span id="proposalStatusPill" class="pill warn">PENDING</span>
            <span id="proposalId" class="proposal-id mono">—</span>
          </div>
          <div class="state-grid">
            <div class="kv"><div class="k">Symbol / Price</div><div class="v mono" id="proposalPrice">—</div></div>
            <div class="kv"><div class="k">Amount / Qty</div><div class="v mono" id="proposalAmount">—</div></div>
            <div class="kv"><div class="k">SL / TP / Trail</div><div class="v mono" id="proposalExits">—</div></div>
            <div class="kv"><div class="k">Expires (UTC)</div><div class="v mono" id="proposalExpiry">—</div></div>
            <div class="kv span2"><div class="k">Reason</div><div class="v reason" id="proposalReason">—</div></div>
          </div>
        </div>
        <div class="proposal-actions">
          <button type="button" class="btn" id="approveBtn" onclick="proposalAction('approve')">Approve</button>
          <button type="button" class="btn secondary" id="rejectBtn" onclick="proposalAction('reject')">Reject</button>
        </div>
      </div>
      <div id="proposalMsg" class="proposal-msg"></div>
    </section>

    <section class="kpi-grid" aria-label="Key metrics">
      <div class="card kpi kpi-pnl">
        <div class="label">Realized PnL</div>
        <div class="value mono" id="pnl">—</div>
        <div class="meta">From closed SELL trades</div>
      </div>
      <div class="card kpi">
        <div class="label">Win Rate</div>
        <div class="value mono" id="winrate">—</div>
        <div class="meta" id="wlmeta">Wins / Losses</div>
      </div>
      <div class="card kpi">
        <div class="label">Sell Trades</div>
        <div class="value mono" id="sells">—</div>
        <div class="meta" id="avgpnl">Avg PnL: —</div>
      </div>
      <div class="card kpi open-card">
        <div class="label">Open Position</div>
        <div class="value" id="pos">—</div>
        <div class="meta" id="posmeta">—</div>
      </div>
      <div class="card kpi spent-card">
        <div class="label">Spent Today</div>
        <div class="value mono" id="spent">—</div>
        <div class="meta" id="reserve">Reserve: —</div>
      </div>
      <div class="card kpi config">
        <div class="label">Bot Config</div>
        <div class="value mono" id="symbol">—</div>
        <div class="meta" id="cfgmeta">—</div>
      </div>
    </section>

    <div class="main">
      <section class="card panel signal-panel" aria-label="Live market and signal">
        <h2 class="panel-title">Live Market / Signal</h2>
        <div class="signal-head">
          <div class="signal-cell">
            <div class="k">Price</div>
            <div class="price-val mono" id="price">Not scanned yet</div>
          </div>
          <div class="signal-cell">
            <div class="k">Signal</div>
            <div class="signal-val" id="signal">Not scanned yet</div>
          </div>
        </div>

        <div class="rsi-block">
          <div class="rsi-top">
            <div class="rsi-label">RSI 14 / Momentum</div>
            <div class="rsi-right">
              <span class="rsi-val mono" id="rsiGaugeVal">—</span>
              <span class="rsi-zone" id="rsiZone">Waiting for scan</span>
            </div>
          </div>
          <div class="meter" id="rsiMeterWrap" role="meter" aria-label="RSI 14" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0">
            <div class="meter-fill" id="rsiMeter"></div>
          </div>
          <div class="meter-ticks" aria-hidden="true">
            <span>0</span>
            <span>30 Oversold / 70 Overbought</span>
            <span>100</span>
          </div>
          <div class="rsi-foot">
            <span>Reading</span>
            <span>RSI <b id="rsiText">—</b></span>
          </div>
        </div>

        <div class="state-grid">
          <div class="kv"><div class="k">Trend</div><div class="v" id="trend">—</div></div>
          <div class="kv"><div class="k">EMA 20 / 50</div><div class="v mono" id="emas">—</div></div>
          <div class="kv span2"><div class="k">Confirmation</div><div class="v" id="confirm">—</div></div>
        </div>

        <div class="reasons-block">
          <div class="k">Signal reasons</div>
          <ul class="reasons" id="reasons"><li>Click "Refresh + Scan" to fetch live Binance Spot data and signal.</li></ul>
        </div>
      </section>

      <section class="card panel position-panel" aria-label="Position and risk state">
        <h2 class="panel-title">Position / Risk State</h2>
        <div class="state-grid">
          <div class="kv"><div class="k">Position</div><div class="v" id="posState">—</div></div>
          <div class="kv"><div class="k">Entry Price</div><div class="v mono" id="entry">—</div></div>
          <div class="kv"><div class="k">Quantity</div><div class="v mono" id="qty">—</div></div>
          <div class="kv"><div class="k">Peak Price</div><div class="v mono" id="peak">—</div></div>
          <div class="kv span2"><div class="k">SL / TP / Trail</div><div class="v mono" id="exits">—</div></div>
          <div class="kv span2"><div class="k">Last Buy</div><div class="v mono" id="lastbuy">—</div></div>
        </div>

        <div class="safety">
          <div class="k">Safety</div>
          <div class="safety-list">
            <span>Spot only</span>
            <span>No withdrawals</span>
            <span>DRY_RUN recommended</span>
          </div>
          <p>Signals are not profit guarantees. Trading carries risk.</p>
        </div>
      </section>
    </div>

    <section class="card journal" aria-label="Recent journal events">
      <h2 class="panel-title">Recent Journal Events</h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Time (UTC)</th>
              <th scope="col">Action</th>
              <th scope="col">Price</th>
              <th scope="col">Quote USDT</th>
              <th scope="col">Qty</th>
              <th scope="col">Status</th>
              <th scope="col">Reason</th>
            </tr>
          </thead>
          <tbody id="rows"><tr><td colspan="7" class="empty">Loading...</td></tr></tbody>
        </table>
      </div>
      <div class="footer">
        <span>Spot-only bot. Keep <code>DRY_RUN=true</code> until checks pass.</span>
        <span id="footerTime">—</span>
      </div>
    </section>
  </div>

<script>
const $ = (id) => document.getElementById(id);

/* Client-side access gate. NOTE: this only hides the UI — the API itself is not
   protected by this check. Real security needs backend auth + HTTPS.
   Change the password by replacing the SHA-256 hash below. */
const GATE_KEY = 'rawblock_gate_unlocked';
const GATE_PASSWORD_SHA256 = '99fcdec7939802078c9109390bda5d4efba6fb906bd9160b07d41dc712eeff16';
let dashboardStarted = false;

async function sha256Hex(text){
  if(!(window.crypto && window.crypto.subtle)){
    throw new Error('Web Crypto unavailable — open this dashboard over HTTPS or localhost.');
  }
  const bytes = new TextEncoder().encode(text);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return Array.from(new Uint8Array(digest)).map(b => b.toString(16).padStart(2, '0')).join('');
}

function startDashboard(){
  if(dashboardStarted) return;
  dashboardStarted = true;
  loadStatus(false);
  setInterval(() => loadStatus(false), 15000);
}

function showDashboard(){
  const gate = $('gate');
  if(gate) gate.remove();
  const app = $('app');
  if(app) app.hidden = false;
  startDashboard();
}

async function unlockDashboard(e){
  if(e) e.preventDefault();
  const input = $('gatePassword');
  const err = $('gateError');
  if(!input || !err) return;
  const value = input.value;
  if(!value){
    err.textContent = 'Enter a password.';
    input.focus();
    return;
  }
  let digest = '';
  try{
    digest = await sha256Hex(value);
  } catch(ex){
    err.textContent = ex.message;
    return;
  }
  if(digest === GATE_PASSWORD_SHA256){
    err.textContent = '';
    try { sessionStorage.setItem(GATE_KEY, '1'); } catch(_){ /* storage blocked */ }
    showDashboard();
  } else {
    err.textContent = 'Access denied — wrong password.';
    input.value = '';
    input.focus();
  }
}

(function initGate(){
  let unlocked = false;
  try { unlocked = sessionStorage.getItem(GATE_KEY) === '1'; } catch(_){ /* storage blocked */ }
  if(unlocked){
    showDashboard();
    return;
  }
  const form = $('gateForm');
  if(form) form.addEventListener('submit', unlockDashboard);
  const input = $('gatePassword');
  if(input) setTimeout(() => input.focus(), 60);
})();

function esc(s){
  return String(s ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

function fmt(n, d = 4){
  if(n === null || n === undefined || n === '') return '—';
  const x = Number(n);
  return Number.isFinite(x) ? x.toFixed(d) : String(n);
}

function setText(id, value){
  const el = $(id);
  if(!el) return;
  const next = String(value);
  if(el.textContent !== next) el.textContent = next;
}

function toast({type = 'info', title = 'Notice', message = '', duration = 4200} = {}){
  const wrap = $('toastWrap');
  if(!wrap) return;
  const el = document.createElement('div');
  el.className = 'toast ' + type;
  const labels = {success: 'Success', error: 'Error', info: 'Notice'};
  el.innerHTML = `
    <div class="toast-body">
      <div class="toast-type">${labels[type] || 'Notice'}</div>
      <div class="toast-title">${esc(title)}</div>
      ${message ? `<div class="toast-msg">${esc(message)}</div>` : ''}
    </div>
    <button type="button" class="toast-close" aria-label="Close notification" onclick="this.closest('.toast').classList.add('out');setTimeout(()=>this.closest('.toast')?.remove(),160)">X</button>
    <div class="toast-bar"><span style="animation-duration:${Number(duration) || 4200}ms"></span></div>
  `;
  wrap.appendChild(el);
  setTimeout(() => {
    if(!el.isConnected) return;
    el.classList.add('out');
    setTimeout(() => el.remove(), 160);
  }, duration);
}

function setRsi(rsi){
  const meter = $('rsiMeter');
  const wrap = $('rsiMeterWrap');
  const valEl = $('rsiGaugeVal');
  const zone = $('rsiZone');
  const text = $('rsiText');
  if(!meter) return;

  if(rsi === null || rsi === undefined || rsi === '' || !Number.isFinite(Number(rsi))){
    meter.style.transform = 'scaleX(0)';
    meter.className = 'meter-fill';
    if(wrap) wrap.setAttribute('aria-valuenow', '0');
    if(valEl) valEl.textContent = '—';
    if(zone){ zone.textContent = 'Waiting for scan'; zone.style.color = '#BFBFBF'; }
    if(text) text.textContent = '—';
    return;
  }

  const v = Math.max(0, Math.min(100, Number(rsi)));
  meter.style.transform = 'scaleX(' + (v / 100) + ')';
  if(wrap) wrap.setAttribute('aria-valuenow', String(Math.round(v)));
  if(valEl) valEl.textContent = v.toFixed(1);
  if(text) text.textContent = v.toFixed(2);

  if(v >= 70){
    meter.className = 'meter-fill hot';
    if(zone){ zone.textContent = 'Overbought'; zone.style.color = '#FFA500'; }
  } else if(v <= 30){
    meter.className = 'meter-fill cool';
    if(zone){ zone.textContent = 'Oversold'; zone.style.color = '#FFFFFF'; }
  } else {
    meter.className = 'meter-fill';
    if(zone){ zone.textContent = 'Neutral'; zone.style.color = '#FFFFFF'; }
  }
}

let currentProposalId = null;
let botPaused = false;

async function togglePause(){
  const btn = $('pauseBtn');
  btn.disabled = true;
  try{
    const res = await fetch('/api/bot/' + (botPaused ? 'resume' : 'pause'), {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: '{}'
    });
    const data = await res.json();
    if(!data.ok) toast({type: 'error', title: 'Action failed', message: data.error || 'Failed'});
    else toast({
      type: 'success',
      title: botPaused ? 'Bot resumed' : 'Bot paused',
      message: botPaused ? 'Scanning cycles will continue.' : 'Bot will skip new scan cycles until resumed.'
    });
    await loadStatus(false);
  } catch(e){
    toast({type: 'error', title: 'Connection error', message: e.message});
  } finally {
    btn.disabled = false;
  }
}

async function createProposal(){
  const btn = $('proposeBtn');
  btn.disabled = true;
  btn.textContent = 'Checking...';
  try{
    const res = await fetch('/api/proposal/create', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: '{}'
    });
    const data = await res.json();
    if(!data.ok){
      toast({type: 'error', title: 'No proposal created', message: data.error || 'No proposal created'});
    } else {
      toast({
        type: 'success',
        title: 'Proposal created',
        message: (data.proposal?.side || 'Trade') + ' proposal is waiting for your approval.'
      });
    }
    await loadStatus(true);
  } catch(e){
    toast({type: 'error', title: 'Connection error', message: e.message});
  } finally {
    btn.disabled = false;
    btn.textContent = 'Propose Now';
  }
}

function renderProposal(p){
  const card = $('proposalCard');
  if(!p || !['PENDING', 'APPROVED'].includes(p.status)){
    if(p && ['REJECTED', 'EXPIRED', 'EXECUTED', 'CANCELLED'].includes(p.status)){
      card.style.display = 'block';
      $('proposalSide').className = 'pill neutral';
      $('proposalSide').textContent = p.side || '—';
      $('proposalStatusPill').className = 'pill ' + (p.status === 'EXECUTED' ? 'ok' : (p.status === 'EXPIRED' ? 'warn' : 'neutral'));
      $('proposalStatusPill').textContent = p.status;
      $('proposalId').textContent = p.id || '—';
      $('proposalPrice').textContent = (p.symbol || '—') + ' @ ' + fmt(p.price, 4) + ' USDT';
      $('proposalAmount').textContent = (p.quote_amount_usdt ? Number(p.quote_amount_usdt).toFixed(2) + ' USDT' : '—') + (p.qty ? ' / qty ' + fmt(p.qty, 8) : '');
      $('proposalExits').textContent = `${p.stop_loss_pct ?? '—'}% / ${p.take_profit_pct ?? '—'}% / ${p.trailing_stop_pct ?? '—'}%`;
      $('proposalExpiry').textContent = p.expires_at_utc || '—';
      $('proposalReason').textContent = p.reason || '—';
      $('approveBtn').style.display = 'none';
      $('rejectBtn').style.display = 'none';
      $('proposalMsg').textContent = p.note
        ? ('Note: ' + p.note)
        : (p.status === 'EXECUTED'
          ? 'Executed at ' + (p.executed_at_utc || '') + ' price ' + fmt(p.execution_price, 4)
          : 'No action needed.');
      currentProposalId = null;
      return;
    }
    card.style.display = 'none';
    currentProposalId = null;
    return;
  }

  currentProposalId = p.id;
  card.style.display = 'block';
  $('proposalSide').className = 'pill ' + (p.side === 'BUY' ? 'ok' : (p.side === 'SELL' ? 'bad' : 'neutral'));
  $('proposalSide').textContent = p.side || '—';
  $('proposalStatusPill').className = 'pill ' + (p.status === 'APPROVED' ? 'ok' : 'warn');
  $('proposalStatusPill').textContent = p.status;
  $('proposalId').textContent = p.id || '—';
  $('proposalPrice').textContent = (p.symbol || '—') + ' @ ' + fmt(p.price, 4) + ' USDT';
  $('proposalAmount').textContent = (p.quote_amount_usdt ? Number(p.quote_amount_usdt).toFixed(2) + ' USDT' : '—') + (p.qty ? ' / qty ' + fmt(p.qty, 8) : '');
  $('proposalExits').textContent = `${p.stop_loss_pct ?? '—'}% / ${p.take_profit_pct ?? '—'}% / ${p.trailing_stop_pct ?? '—'}%`;
  $('proposalExpiry').textContent = p.expires_at_utc || '—';
  $('proposalReason').textContent = p.reason || '—';
  const pending = p.status === 'PENDING';
  $('approveBtn').style.display = pending ? '' : 'none';
  $('rejectBtn').style.display = pending ? '' : 'none';
  $('proposalMsg').textContent = pending
    ? 'Bot is waiting for your decision. Approve to execute (bot re-checks risk before placing order).'
    : 'Approved — bot will execute on next cycle.';
}

async function proposalAction(action){
  if(!currentProposalId) return;
  const approveBtn = $('approveBtn');
  const rejectBtn = $('rejectBtn');
  approveBtn.disabled = true;
  rejectBtn.disabled = true;
  $('proposalMsg').textContent = (action === 'approve' ? 'Approving...' : 'Rejecting...');
  try{
    const res = await fetch('/api/proposal/' + action, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: currentProposalId})
    });
    const data = await res.json();
    if(!data.ok){
      $('proposalMsg').textContent = 'Error: ' + (data.error || 'Unknown error');
      toast({type: 'error', title: 'Action failed', message: data.error || 'Unknown error'});
    } else {
      $('proposalMsg').textContent = action === 'approve' ? 'Approved. Bot will execute on next cycle.' : 'Rejected.';
      toast({
        type: 'success',
        title: action === 'approve' ? 'Proposal approved' : 'Proposal rejected',
        message: action === 'approve'
          ? 'Bot will execute on the next cycle (risk re-checked).'
          : 'No trade will be executed for this proposal.'
      });
    }
    await loadStatus(false);
  } catch(e){
    $('proposalMsg').textContent = 'Error: ' + e.message;
    toast({type: 'error', title: 'Connection error', message: e.message});
  } finally {
    approveBtn.disabled = false;
    rejectBtn.disabled = false;
  }
}

async function loadStatus(withScan = false){
  const btn = $('scanBtn');
  const app = $('app');
  if(withScan){
    btn.disabled = true;
    btn.textContent = 'Scanning...';
    app.classList.add('scanning');
  }
  try{
    const res = await fetch('/api/status' + (withScan ? '?scan=1' : ''), {cache: 'no-store'});
    const data = await res.json();
    const cfg = data.config || {};
    const st = data.state || {};
    const sum = data.summary || {};
    const pos = st.position;

    renderProposal(data.pending_proposal);
    botPaused = !!(st.paused);
    $('pausedBadge').style.display = botPaused ? '' : 'none';
    $('pauseBtn').textContent = botPaused ? 'Resume Bot' : 'Pause Bot';

    const mode = $('modeBadge');
    mode.className = 'pill ' + (cfg.dry_run ? 'dry' : 'live');
    mode.textContent = cfg.dry_run ? 'DRY RUN' : 'LIVE';

    const pnl = Number(sum.realized_pnl_usdt || 0);
    $('pnl').innerHTML = `<span class="${pnl >= 0 ? 'good' : 'bad'}">${pnl.toFixed(4)} <span class="unit">USDT</span></span>`;
    setText('winrate', Number(sum.win_rate_pct || 0).toFixed(2) + '%');
    setText('wlmeta', `Wins ${sum.wins || 0} / Losses ${sum.losses || 0}`);
    setText('sells', String(sum.sell_trades || 0));
    setText('avgpnl', `Avg PnL: ${Number(sum.avg_pnl_usdt || 0).toFixed(4)} USDT`);

    $('pos').innerHTML = pos ? '<span class="pill warn">OPEN</span>' : '<span class="pill ok">NONE</span>';
    setText('posmeta', pos ? (pos.symbol || cfg.symbol || '—') : 'No open position');
    setText('spent', Number(st.spent_today_usdt || 0).toFixed(2) + ' USDT');
    setText('reserve', `Reserve: ${Number(cfg.min_usdt_reserve || 0).toFixed(2)} / Max daily: ${Number(cfg.max_daily_spend_usdt || 0).toFixed(2)}`);
    setText('symbol', cfg.symbol || '—');
    setText('cfgmeta', `${cfg.strategy_mode || '—'} • ${cfg.signal_interval || '—'}${cfg.use_confirmation ? (' + ' + (cfg.confirm_interval || '')) : ''} • SL ${cfg.stop_loss_pct}% / TP ${cfg.take_profit_pct}% / Trail ${cfg.trailing_stop_pct}% • Approval ${cfg.approval_mode ? 'ON' : 'OFF'}`);

    $('posState').innerHTML = pos ? '<span class="pill warn">OPEN</span>' : '<span class="pill neutral">FLAT</span>';
    setText('entry', pos ? fmt(pos.entry_price, 4) : '—');
    setText('qty', pos ? fmt(pos.qty, 8) : '—');
    setText('peak', pos ? fmt(pos.peak_price, 4) : '—');
    setText('exits', pos
      ? `${pos.stop_loss_pct}% / ${pos.take_profit_pct}% / ${pos.trailing_stop_pct}%`
      : `${cfg.stop_loss_pct}% / ${cfg.take_profit_pct}% / ${cfg.trailing_stop_pct}%`);
    setText('lastbuy', st.last_buy_price ? `${fmt(st.last_buy_price, 4)} (${st.last_buy_at || ''})` : '—');

    if(data.live){
      const live = data.live;
      if(live.ok){
        setText('price', fmt(live.price, 4) + ' USDT');
        $('signal').innerHTML = live.signal === 'BUY'
          ? '<span class="pill ok">BUY</span>'
          : (live.signal === 'SELL' ? '<span class="pill bad">SELL</span>' : '<span class="pill neutral">WAIT</span>');
        setText('trend', live.trend || '—');
        setText('emas', `${fmt(live.ema_20, 4)} / ${fmt(live.ema_50, 4)}`);
        setText('confirm', live.confirm_interval ? `${live.confirm_interval}: ${live.confirm_signal || '—'}` : 'off');
        setRsi(live.rsi_14);
        $('reasons').innerHTML = (live.reasons || []).map(r => `<li>${esc(r)}</li>`).join('') || '<li>No reasons returned.</li>';
      } else {
        $('signal').innerHTML = '<span class="pill bad">SCAN ERROR</span>';
        $('reasons').innerHTML = `<li>${esc(live.error || 'Unknown error')}</li>`;
        setRsi(null);
      }
    }

    const rows = (data.recent_trades || []).map(r => {
      const action = String(r.action || '').toUpperCase();
      const actionPill = action === 'BUY'
        ? '<span class="pill ok">BUY</span>'
        : (action === 'SELL' ? '<span class="pill bad">SELL</span>' : esc(action));
      const status = String(r.status || '');
      const statusPill = status === 'DRY_RUN'
        ? '<span class="pill warn">DRY RUN</span>'
        : (status ? `<span class="pill neutral">${esc(status)}</span>` : '—');
      return `<tr>
        <td class="mono">${esc(r.timestamp_utc || '')}</td>
        <td>${actionPill}</td>
        <td class="mono">${esc(r.price || '')}</td>
        <td class="mono">${esc(r.quote_amount_usdt || '')}</td>
        <td class="mono">${esc(r.quantity_base || '')}</td>
        <td>${statusPill}</td>
        <td>${esc(r.reason || '')}</td>
      </tr>`;
    }).join('');
    $('rows').innerHTML = rows || '<tr><td colspan="7" class="empty">No journal events yet. Bot is deployed in DRY_RUN mode — events will appear after the bot runs.</td></tr>';

    const t = data.server_time_utc || new Date().toISOString();
    $('lastUpdated').textContent = 'Last updated: ' + t + (withScan ? ' (live scan)' : '');
    $('footerTime').textContent = 'Server time: ' + t;
  } catch(e){
    $('lastUpdated').textContent = 'Connection issue: ' + e.message + ' — retrying automatically.';
    $('reasons').innerHTML = '<li>Could not reach API. The dashboard will retry automatically.</li>';
  } finally {
    btn.disabled = false;
    btn.textContent = 'Refresh + Scan';
    app.classList.remove('scanning');
  }
}

// Dashboard start is handled by initGate() / showDashboard() after unlock.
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
        if path == "/favicon.svg":
            here = os.path.dirname(os.path.abspath(__file__))
            fav = os.path.join(here, "frontend", "favicon.svg")
            if os.path.exists(fav):
                with open(fav, "rb") as f:
                    return self._send(200, f.read(), "image/svg+xml; charset=utf-8")
            return self._send(404, b"", "text/plain; charset=utf-8")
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
