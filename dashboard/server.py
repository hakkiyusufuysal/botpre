"""
PolyTrader Web Dashboard — FastAPI Backend
Gerçek zamanlı pozisyon, sinyal sağlığı, risk izleme.
"""
import asyncio
import json
import logging
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger(__name__)

app = FastAPI(title="PolyTrader Dashboard", version="1.0")

# Global bot reference — set by main.py
_bot = None
_health_monitor = None
_error_log: list[dict] = []


def set_bot(bot):
    global _bot
    _bot = bot


def set_health_monitor(monitor):
    global _health_monitor
    _health_monitor = monitor


def log_error(source: str, message: str, level: str = "error"):
    """Hata loguna ekle (dashboard'da gosterilecek)."""
    _error_log.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "message": message,
        "level": level,
    })
    # Son 200 hata tut
    if len(_error_log) > 200:
        _error_log.pop(0)


# ============================================================
# API ENDPOINTS
# ============================================================

@app.get("/", response_class=HTMLResponse)
async def index():
    """Ana dashboard sayfasi."""
    html_path = Path(__file__).parent / "templates" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/status")
async def get_status():
    """Bot durumu, bakiye, P&L, regime."""
    if not _bot:
        return {"error": "Bot bagli degil", "connected": False}

    try:
        engine = _bot.paper_engine
        stats = engine.get_stats()
        equity = engine.balance + sum(
            p.current_value for p in engine.positions.values()
        )

        return {
            "connected": True,
            "live_mode": getattr(_bot, "live_mode", False),
            "halted": getattr(_bot, "_halted", False),
            "balance": round(engine.balance, 2),
            "equity": round(equity, 2),
            "initial_balance": round(engine.initial_balance, 2),
            "total_pnl": round(stats.total_pnl, 2),
            "total_pnl_pct": round(stats.total_pnl_pct, 1),
            "win_rate": round(stats.win_rate, 1),
            "total_trades": stats.total_trades,
            "winning_trades": stats.winning_trades,
            "losing_trades": stats.losing_trades,
            "sharpe": round(stats.sharpe_ratio, 2) if stats.sharpe_ratio else 0,
            "max_drawdown": round(stats.max_drawdown, 1),
            "open_positions": len(engine.positions),
            "regime": getattr(_bot, "regime", None) and _bot.regime.regime or "unknown",
            "in_recovery": getattr(_bot, "drawdown", None) and _bot.drawdown.in_recovery or False,
            "drawdown_pct": getattr(_bot, "drawdown", None) and round(_bot.drawdown.drawdown_pct * 100, 1) or 0,
            "daily_loss": round(getattr(_bot, "_daily_loss", 0), 2),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        log_error("status", str(e))
        return {"error": str(e), "connected": True}


@app.get("/api/positions")
async def get_positions():
    """Acik pozisyonlar."""
    if not _bot:
        return []

    try:
        positions = []
        for mid, pos in _bot.paper_engine.positions.items():
            hold_time = (datetime.now(timezone.utc) - pos.opened_at).total_seconds() / 3600
            positions.append({
                "market_id": pos.market_id,
                "question": pos.market_question[:80],
                "side": pos.side,
                "entry_price": round(pos.entry_price, 4),
                "current_price": round(pos.current_price, 4),
                "size": round(pos.size, 2),
                "cost": round(pos.cost_basis, 2),
                "value": round(pos.current_value, 2),
                "pnl": round(pos.unrealized_pnl, 2),
                "pnl_pct": round(pos.unrealized_pnl_pct, 1),
                "peak_pnl_pct": round(pos.peak_pnl_pct, 1),
                "hold_hours": round(hold_time, 1),
                "source": pos.signal_source,
                "sectors": pos.sectors,
            })
        return sorted(positions, key=lambda x: abs(x["pnl"]), reverse=True)
    except Exception as e:
        log_error("positions", str(e))
        return []


@app.get("/api/trades")
async def get_trades(limit: int = 50):
    """Son kapanmis trade'ler."""
    if not _bot:
        return []

    try:
        trades = []
        for t in _bot.paper_engine.closed_trades[-limit:]:
            trades.append({
                "question": t.market_question[:80],
                "side": t.side,
                "entry": round(t.entry_price, 4),
                "exit": round(t.exit_price, 4),
                "pnl": round(t.pnl, 2),
                "pnl_pct": round(t.pnl_pct, 1),
                "reason": t.close_reason,
                "source": t.signal_source,
                "closed_at": t.closed_at.isoformat() if t.closed_at else "",
                "hold_hours": round(
                    (t.closed_at - t.opened_at).total_seconds() / 3600, 1
                ) if t.closed_at and t.opened_at else 0,
            })
        return list(reversed(trades))
    except Exception as e:
        log_error("trades", str(e))
        return []


@app.get("/api/signals")
async def get_signals():
    """Son sinyaller ve kararlar."""
    if not _bot:
        return {"buffer": [], "decisions": []}

    try:
        combiner = _bot.signal_combiner

        buffer = []
        for s in combiner._signal_buffer[-20:]:
            buffer.append({
                "source": s.source,
                "direction": s.direction,
                "strength": round(s.strength, 2),
                "confidence": round(s.confidence, 2),
                "reasoning": s.reasoning[:120],
                "urgency": s.urgency,
                "timestamp": s.timestamp.isoformat() if s.timestamp else "",
            })

        decisions = []
        for d in combiner.recent_decisions[-20:]:
            decisions.append({
                "action": d.action.value,
                "market": d.market_query[:60],
                "score": round(d.combined_score, 3),
                "confidence": round(d.confidence, 2),
                "size_pct": round(d.position_size_pct * 100, 2),
                "reasoning": d.reasoning[:150],
                "urgency": d.urgency,
                "timestamp": d.timestamp.isoformat() if d.timestamp else "",
            })

        return {"buffer": buffer, "decisions": list(reversed(decisions))}
    except Exception as e:
        log_error("signals", str(e))
        return {"buffer": [], "decisions": []}


@app.get("/api/health")
async def get_health():
    """Sinyal kaynaklarinin sagligi."""
    if _health_monitor:
        return _health_monitor.get_report()

    # Health monitor yoksa basit durum dondur
    sources = {}
    if _bot:
        # Tweet fetcher health
        fetcher = getattr(_bot, "tweet_fetcher", None)
        if fetcher and hasattr(fetcher, "get_health_report"):
            sources["twitter"] = fetcher.get_health_report()
        else:
            sources["twitter"] = {"status": "unknown"}

        sources["geopolitical"] = {"status": "unknown"}
        sources["capitol_trades"] = {"status": "unknown"}
        sources["financial_data"] = {"status": "unknown"}
        sources["cross_sentiment"] = {"status": "unknown"}

    return {"sources": sources, "overall": "unknown"}


@app.get("/api/risk")
async def get_risk():
    """Risk yonetimi durumu."""
    if not _bot:
        return {}

    try:
        # Regime
        regime = "unknown"
        regime_mult = 1.0
        if hasattr(_bot, "regime"):
            regime = _bot.regime.regime
            regime_mult = _bot.regime.position_size_multiplier

        # Drawdown
        dd_pct = 0
        dd_mult = 1.0
        in_recovery = False
        if hasattr(_bot, "drawdown"):
            dd_pct = round(_bot.drawdown.drawdown_pct * 100, 1)
            dd_mult = _bot.drawdown.size_multiplier
            in_recovery = _bot.drawdown.in_recovery

        # Sektor dagilimi
        sectors = {}
        for mid, pos in _bot.paper_engine.positions.items():
            for sec in pos.sectors:
                sectors[sec] = sectors.get(sec, 0) + 1

        return {
            "regime": regime,
            "regime_multiplier": round(regime_mult, 2),
            "drawdown_pct": dd_pct,
            "drawdown_multiplier": round(dd_mult, 2),
            "in_recovery": in_recovery,
            "halted": getattr(_bot, "_halted", False),
            "daily_loss": round(getattr(_bot, "_daily_loss", 0), 2),
            "sector_exposure": sectors,
        }
    except Exception as e:
        log_error("risk", str(e))
        return {}


@app.get("/api/attribution")
async def get_attribution():
    """Sinyal kaynagi bazli performans."""
    if not _bot or not hasattr(_bot, "attribution"):
        return {}

    try:
        attr = _bot.attribution.get_stats()
        result = {}
        for source, stats in attr.items():
            result[source] = {
                "total_trades": stats.total_trades,
                "wins": stats.wins,
                "losses": stats.losses,
                "win_rate": round(stats.win_rate, 1),
                "total_pnl": round(stats.total_pnl, 2),
                "avg_pnl": round(stats.avg_pnl, 2),
            }
        return result
    except Exception as e:
        log_error("attribution", str(e))
        return {}


@app.get("/api/errors")
async def get_errors(limit: int = 50):
    """Son hatalar."""
    return _error_log[-limit:]


# ============================================================
# WEBSOCKET — GERCEK ZAMANLI GUNCELLEME
# ============================================================

@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            # Her 5 saniyede durum gonder
            status = await get_status()
            positions = await get_positions()
            health = await get_health()
            errors = await get_errors(10)

            await ws.send_json({
                "type": "update",
                "status": status,
                "positions": positions,
                "health": health,
                "errors": errors,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            await asyncio.sleep(5)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning(f"WebSocket error: {e}")


# ============================================================
# SERVER BASLATMA
# ============================================================

def start_dashboard(bot, port: int = 8501):
    """Dashboard'u ayri thread'de baslat."""
    import threading
    import uvicorn

    set_bot(bot)

    def run():
        uvicorn.run(app, host="0.0.0.0", port=port, log_level="warning")

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    logger.info(f"Dashboard started at http://localhost:{port}")
    return thread
