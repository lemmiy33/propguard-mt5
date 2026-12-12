from __future__ import annotations

import asyncio
import uuid
from collections import deque
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ai_analyzer import analyze_market, compute_atr, compute_chart_overlays, compute_mtf_supply_volume
from ai_command import handle_ai_command
from config import load_config, save_config
from models import (
    LogEntry,
    ModifyPositionRequest,
    MT5Config,
    PlaceOrderRequest,
    PropFirmRules,
    RiskConfig,
    StrategyConfig,
    now_iso,
)
from mt5_bridge import MT5Bridge
from news_feed import fetch_myfxbook_news
from risk_manager import PropFirmRiskManager
from strategy_engine import StrategyEngine
from window_mirror import capture_mt5_jpeg, focus_or_launch_mt5

app_config = load_config()
logs_buffer: deque[LogEntry] = deque(maxlen=150)


def add_log(level: str, source: str, message: str) -> None:
    logs_buffer.appendleft(
        LogEntry(
            id=uuid.uuid4().hex[:10],
            timestamp=now_iso(),
            level=level,  # type: ignore[arg-type]
            source=source,
            message=message,
        )
    )


bridge = MT5Bridge(app_config.mt5)
risk_manager = PropFirmRiskManager(app_config, bridge, add_log)
strategy_engine = StrategyEngine(bridge, risk_manager, add_log)
risk_manager.on_lockout = strategy_engine.pause_all_for_risk


@asynccontextmanager
async def lifespan(_: FastAPI):
    ok, msg = bridge.connect()
    add_log("success" if ok and bridge.is_live_mt5 else "info", "MT5Bridge", msg)
    strategy_engine.start()
    yield
    await strategy_engine.stop()


app = FastAPI(title="PropFirm MT5 Trading Platform", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class LotCalcRequest(BaseModel):
    symbol: str
    risk_pct: float
    sl_pips: float


class SimPnlTestRequest(BaseModel):
    delta_usd: float


class AICommandRequest(BaseModel):
    prompt: str
    dry_run: bool = True


@app.get("/api/health")
def health():
    return {"status": "ok", "mt5_live": bridge.is_live_mt5}


@app.get("/api/state")
def get_state(symbol: str = "EURUSD", timeframe: str = "M5"):
    account = bridge.get_account_info()
    positions = bridge.get_positions()
    risk = risk_manager.evaluate(account, positions)
    tick = bridge.get_tick(symbol)
    candles = bridge.get_candles(symbol, timeframe, count=120)
    return {
        "account": account.model_dump(),
        "positions": [p.model_dump() for p in positions],
        "risk": risk.model_dump(),
        "tick": tick.model_dump(),
        "candles": [c.model_dump() for c in candles],
        "strategies": [s.model_dump() for s in strategy_engine.list_strategies()],
        "symbols": app_config.mt5.default_symbols,
        "mt5_config": app_config.mt5.model_dump(exclude={"password"}),
        "rules": app_config.rules.model_dump(),
        "logs": [l.model_dump() for l in list(logs_buffer)[:60]],
    }


@app.post("/api/mt5/connect")
def connect_mt5(cfg: MT5Config):
    # Preserve existing password if omitted in UI update
    if not cfg.password and app_config.mt5.password:
        cfg.password = app_config.mt5.password
    app_config.mt5 = cfg
    save_config(app_config)
    ok, msg = bridge.connect(cfg)
    add_log("success" if ok and bridge.is_live_mt5 else "info", "MT5Bridge", msg)
    if not ok and cfg.mode == "mt5":
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": ok, "message": msg, "mt5_live": bridge.is_live_mt5}


@app.post("/api/mt5/focus-window")
def focus_mt5_window():
    acc = bridge.get_account_info()
    ok, msg = focus_or_launch_mt5(acc.login if acc.mode == "mt5" else None)
    add_log("info" if ok else "warning", "MT5Window", msg)
    return {"ok": ok, "message": msg}


@app.get("/api/mt5/window-stream")
async def mt5_window_stream():
    async def frame_generator():
        while True:
            acc = bridge.get_account_info()
            login = acc.login if acc.mode == "mt5" else None
            jpg = capture_mt5_jpeg(login)
            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            )
            await asyncio.sleep(0.22)

    return StreamingResponse(
        frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/orders")
def place_order(req: PlaceOrderRequest):
    account = bridge.get_account_info()
    positions = bridge.get_positions()
    risk_status = risk_manager.evaluate(account, positions)
    if risk_status.is_locked_out:
        raise HTTPException(status_code=403, detail=risk_status.lockout_reason or "Trading locked out")

    can_trade, reason = risk_manager.can_open_trade(len(positions))
    if not can_trade:
        add_log("warning", "OrderTicket", f"Blocked: {reason}")
        raise HTTPException(status_code=403, detail=reason)

    ok, msg, pos = bridge.place_market_order(req)
    add_log("success" if ok else "error", "OrderTicket", msg)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg, "position": pos.model_dump() if pos else None}


@app.post("/api/orders/calc-lot")
def calc_lot(req: LotCalcRequest):
    account = bridge.get_account_info()
    risk_usd = account.balance * (req.risk_pct / 100.0)
    lot = bridge.calculate_lot_by_risk(req.symbol, risk_usd, req.sl_pips)
    return {"lot": lot, "risk_usd": round(risk_usd, 2)}


@app.post("/api/positions/{ticket}/close")
def close_position(ticket: int):
    ok, msg = bridge.close_position(ticket)
    add_log("info" if ok else "error", "Positions", msg)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.patch("/api/positions/{ticket}")
def modify_position(ticket: int, req: ModifyPositionRequest):
    ok, msg = bridge.modify_position(ticket, req.sl, req.tp)
    add_log("info" if ok else "error", "Positions", msg)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg}


@app.post("/api/positions/close-all")
def close_all():
    msgs = bridge.close_all_positions()
    add_log("warning", "RiskGuard", f"Flatten All executed ({len(msgs)} closed).")
    return {"ok": True, "messages": msgs}


@app.put("/api/risk/config")
def update_risk_config(cfg: RiskConfig):
    updated = risk_manager.update_config(cfg)
    return updated.model_dump()


@app.post("/api/risk/unlock")
def unlock_trading():
    risk_manager.unlock()
    return {"ok": True}


@app.post("/api/risk/reset-day")
def reset_day():
    account = bridge.get_account_info()
    risk_manager.reset_day(account.balance)
    return {"ok": True, "day_start_balance": account.balance}


@app.post("/api/simulator/adjust-balance")
def sim_adjust_balance(req: SimPnlTestRequest):
    if bridge.is_live_mt5:
        raise HTTPException(status_code=400, detail="Only available in Simulator mode")
    new_bal = bridge.sim.adjust_balance(req.delta_usd)
    add_log("warning", "Simulator", f"Simulated balance adjusted by ${req.delta_usd:+,.2f} -> ${new_bal:,.2f}")
    return {"balance": new_bal}


@app.put("/api/rules")
def update_rules(rules: PropFirmRules):
    app_config.rules = rules
    save_config(app_config)
    add_log("info", "Rules", f"Updated prop-firm rules ({rules.firm_name} · {rules.current_phase})")
    return rules.model_dump()


@app.get("/api/news")
def get_news(limit: int = 12):
    return {"items": fetch_myfxbook_news(limit=limit)}


@app.post("/api/ai/command")
def run_ai_command(req: AICommandRequest):
    return handle_ai_command(
        prompt=req.prompt,
        dry_run=req.dry_run,
        bridge=bridge,
        risk_manager=risk_manager,
        log_fn=add_log,
    )


@app.get("/api/ai/analysis")
def get_ai_analysis(symbol: str = "EURUSD", timeframe: str = "M5"):
    account = bridge.get_account_info()
    positions = bridge.get_positions()
    risk = risk_manager.evaluate(account, positions)
    tick = bridge.get_tick(symbol)
    candles = bridge.get_candles(symbol, timeframe, count=120)
    atr = compute_atr(candles, 14)
    pip_size = tick.point * (10 if tick.digits in (3, 5) else 1)
    atr_pips = round(atr / pip_size, 1) if pip_size > 0 else 20.0
    sl_pips = max(10.0, round(atr_pips * 1.4, 1)) if atr_pips > 0 else 20.0
    risk_usd = account.balance * (app_config.risk.max_risk_per_trade_pct / 100.0)
    rec_lot = bridge.calculate_lot_by_risk(symbol, risk_usd, sl_pips)
    result = analyze_market(
        symbol=symbol,
        timeframe=timeframe,
        candles=candles,
        tick=tick,
        account=account,
        risk=risk,
        rules=app_config.rules,
        recommended_lot=rec_lot,
    )
    h4_candles = candles if timeframe == "H4" else bridge.get_candles(symbol, "H4", count=150)
    result["overlays"] = compute_chart_overlays(candles, h4_candles, tick.digits)
    tf_map = {
        "M1": candles if timeframe == "M1" else bridge.get_candles(symbol, "M1", count=60),
        "M5": candles if timeframe == "M5" else bridge.get_candles(symbol, "M5", count=60),
        "M15": candles if timeframe == "M15" else bridge.get_candles(symbol, "M15", count=60),
        "H1": candles if timeframe == "H1" else bridge.get_candles(symbol, "H1", count=60),
        "H4": h4_candles,
    }
    result["mtf_zones"] = compute_mtf_supply_volume(tf_map, tick.digits)
    return result


@app.get("/api/strategies")
def get_strategies():
    return [s.model_dump() for s in strategy_engine.list_strategies()]


@app.post("/api/strategies")
def save_strategy(cfg: StrategyConfig):
    rt = strategy_engine.upsert_strategy(cfg)
    return rt.model_dump()


@app.post("/api/strategies/{strategy_id}/toggle")
def toggle_strategy(strategy_id: str, enabled: bool):
    rt = strategy_engine.set_enabled(strategy_id, enabled)
    if not rt:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return rt.model_dump()


@app.delete("/api/strategies/{strategy_id}")
def delete_strategy(strategy_id: str):
    ok = strategy_engine.delete_strategy(strategy_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return {"ok": True}


@app.websocket("/ws")
async def websocket_stream(ws: WebSocket, symbol: str = "EURUSD", timeframe: str = "M5"):
    await ws.accept()
    active_symbol = symbol
    active_tf = timeframe

    async def reader():
        nonlocal active_symbol, active_tf
        try:
            while True:
                msg = await ws.receive_json()
                if "symbol" in msg:
                    active_symbol = str(msg["symbol"])
                if "timeframe" in msg:
                    active_tf = str(msg["timeframe"])
        except Exception:
            pass

    reader_task = asyncio.create_task(reader())
    try:
        while True:
            account = bridge.get_account_info()
            positions = bridge.get_positions()
            risk = risk_manager.evaluate(account, positions)
            tick = bridge.get_tick(active_symbol)
            candles = bridge.get_candles(active_symbol, active_tf, count=120)
            await ws.send_json(
                {
                    "account": account.model_dump(),
                    "positions": [p.model_dump() for p in positions],
                    "risk": risk.model_dump(),
                    "tick": tick.model_dump(),
                    "candles": [c.model_dump() for c in candles],
                    "strategies": [s.model_dump() for s in strategy_engine.list_strategies()],
                    "rules": app_config.rules.model_dump(),
                    "logs": [l.model_dump() for l in list(logs_buffer)[:60]],
                }
            )
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        pass
    finally:
        reader_task.cancel()
