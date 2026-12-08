from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Callable, Optional

from config import DATA_DIR
from models import (
    Candle,
    OrderSide,
    PlaceOrderRequest,
    StrategyConfig,
    StrategyRuntime,
    now_iso,
)
from mt5_bridge import MT5Bridge
from risk_manager import PropFirmRiskManager

STRATEGIES_PATH = DATA_DIR / "strategies.json"


def compute_ema(values: list[float], period: int) -> list[float]:
    if not values:
        return []
    k = 2.0 / (period + 1)
    ema_vals = [values[0]]
    for v in values[1:]:
        ema_vals.append(v * k + ema_vals[-1] * (1.0 - k))
    return ema_vals


def compute_rsi(closes: list[float], period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains: list[float] = []
    losses: list[float] = []
    for i in range(-period, 0):
        diff = closes[i] - closes[i - 1]
        if diff >= 0:
            gains.append(diff)
            losses.append(0.0)
        else:
            gains.append(0.0)
            losses.append(-diff)
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100.0 - (100.0 / (1.0 + rs))


class StrategyEngine:
    """Runs automated MT5 trading strategies with prop-firm risk enforcement."""

    def __init__(
        self,
        bridge: MT5Bridge,
        risk_manager: PropFirmRiskManager,
        log_fn: Callable[[str, str, str], None],
    ) -> None:
        self.bridge = bridge
        self.risk_manager = risk_manager
        self.log = log_fn
        self.strategies: dict[str, StrategyRuntime] = {}
        self._last_candle_time: dict[str, int] = {}
        self._task: Optional[asyncio.Task] = None
        self._load_strategies()

    def _load_strategies(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        if STRATEGIES_PATH.exists():
            try:
                raw = json.loads(STRATEGIES_PATH.read_text(encoding="utf-8"))
                for item in raw:
                    cfg = StrategyConfig.model_validate(item)
                    cfg.enabled = False  # Always start stopped on boot for safety
                    self.strategies[cfg.id] = StrategyRuntime(config=cfg, status="stopped")
                if self.strategies:
                    return
            except Exception:
                pass

        defaults = [
            StrategyConfig(
                id="strat-xauusd-ai",
                name="XAUUSD AI Confluence (1:2 RR)",
                strategy_type="ai_confluence",
                symbol="XAUUSD",
                timeframe="M5",
                volume=0.01,
                sl_pips=30.0,
                tp_pips=60.0,
                fast_ema=9,
                slow_ema=21,
                rsi_period=14,
                enabled=False,
            ),
            StrategyConfig(
                id="strat-eurusd-ema",
                name="EURUSD EMA 9/21 + RSI",
                strategy_type="ema_rsi",
                symbol="EURUSD",
                timeframe="M5",
                volume=0.02,
                sl_pips=20.0,
                tp_pips=40.0,
                fast_ema=9,
                slow_ema=21,
                rsi_period=14,
                enabled=False,
            ),
            StrategyConfig(
                id="strat-xauusd-brk",
                name="XAUUSD Range Breakout",
                strategy_type="breakout",
                symbol="XAUUSD",
                timeframe="M15",
                volume=0.01,
                sl_pips=35.0,
                tp_pips=70.0,
                fast_ema=9,
                slow_ema=21,
                rsi_period=14,
                enabled=False,
            ),
        ]
        for cfg in defaults:
            self.strategies[cfg.id] = StrategyRuntime(config=cfg, status="stopped")
        self._save_strategies()

    def _save_strategies(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        data = [rt.config.model_dump() for rt in self.strategies.values()]
        STRATEGIES_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list_strategies(self) -> list[StrategyRuntime]:
        return list(self.strategies.values())

    def upsert_strategy(self, cfg: StrategyConfig) -> StrategyRuntime:
        existing = self.strategies.get(cfg.id)
        if existing:
            existing.config = cfg
            existing.status = "running" if cfg.enabled else "stopped"
            rt = existing
        else:
            rt = StrategyRuntime(config=cfg, status="running" if cfg.enabled else "stopped")
            self.strategies[cfg.id] = rt
        self._save_strategies()
        self.log("info", "Strategy", f"Saved strategy '{cfg.name}' ({cfg.symbol} {cfg.timeframe})")
        return rt

    def delete_strategy(self, strategy_id: str) -> bool:
        if strategy_id in self.strategies:
            name = self.strategies[strategy_id].config.name
            del self.strategies[strategy_id]
            self._save_strategies()
            self.log("info", "Strategy", f"Deleted strategy '{name}'")
            return True
        return False

    def set_enabled(self, strategy_id: str, enabled: bool) -> Optional[StrategyRuntime]:
        rt = self.strategies.get(strategy_id)
        if not rt:
            return None
        if enabled and self.risk_manager.cfg.is_locked_out:
            rt.config.enabled = False
            rt.status = "paused_risk"
            rt.last_error = "Cannot start: Prop-firm daily drawdown lockout is active."
            self.log("warning", "Strategy", f"Blocked starting '{rt.config.name}': Risk lockout active.")
            return rt

        rt.config.enabled = enabled
        rt.status = "running" if enabled else "stopped"
        rt.last_error = None
        self._save_strategies()
        self.log(
            "success" if enabled else "info",
            "Strategy",
            f"{'Started' if enabled else 'Stopped'} strategy '{rt.config.name}' ({rt.config.symbol})",
        )
        return rt

    def pause_all_for_risk(self, reason: str) -> None:
        for rt in self.strategies.values():
            if rt.config.enabled or rt.status == "running":
                rt.config.enabled = False
                rt.status = "paused_risk"
                rt.last_error = reason
        self._save_strategies()
        self.log("warning", "Strategy", "All automated strategies paused due to prop-firm risk lockout.")

    def _magic_for(self, strategy_id: str) -> int:
        return 70000 + (abs(hash(strategy_id)) % 9000)

    def _evaluate_signal(self, cfg: StrategyConfig, candles: list[Candle]) -> Optional[OrderSide]:
        if len(candles) < max(cfg.slow_ema + 3, cfg.rsi_period + 3, 25):
            return None

        closes = [c.close for c in candles]
        if cfg.strategy_type == "ai_confluence":
            ema9 = compute_ema(closes[:-1], 9)
            ema21 = compute_ema(closes[:-1], 21)
            ema50 = compute_ema(closes[:-1], 50) if len(closes) >= 52 else ema21
            rsi = compute_rsi(closes[:-1], cfg.rsi_period)
            last_c = closes[-2]
            score = 0
            if ema9[-1] > ema21[-1]:
                score += 20
            else:
                score -= 20
            if ema21[-1] > ema50[-1]:
                score += 15
            else:
                score -= 15
            if last_c > ema21[-1]:
                score += 10
            else:
                score -= 10
            if 52 < rsi < 68:
                score += 15
            elif 32 < rsi < 48:
                score -= 15
            # Require >= 70% AI confidence (abs(score) >= 40 -> 50+40=90% or >=20)
            if score >= 35:
                return OrderSide.BUY
            if score <= -35:
                return OrderSide.SELL
            return None

        if cfg.strategy_type == "ema_rsi":
            fast = compute_ema(closes, cfg.fast_ema)
            slow = compute_ema(closes, cfg.slow_ema)
            rsi = compute_rsi(closes[:-1], cfg.rsi_period)
            prev_diff = fast[-3] - slow[-3]
            curr_diff = fast[-2] - slow[-2]
            if prev_diff <= 0 and curr_diff > 0 and rsi > 50.0:
                return OrderSide.BUY
            if prev_diff >= 0 and curr_diff < 0 and rsi < 50.0:
                return OrderSide.SELL
            return None

        # Breakout over last 15 closed bars
        lookback = candles[-17:-2]
        last_closed = candles[-2]
        hi = max(c.high for c in lookback)
        lo = min(c.low for c in lookback)
        if last_closed.close > hi:
            return OrderSide.BUY
        if last_closed.close < lo:
            return OrderSide.SELL
        return None

    async def run_loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(2.0)
                await self.step_once()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                self.log("error", "StrategyEngine", f"Loop error: {exc}")

    async def step_once(self) -> None:
        positions = self.bridge.get_positions()
        for rt in list(self.strategies.values()):
            if not rt.config.enabled:
                continue

            cfg = rt.config
            rt.last_checked_at = now_iso()

            can_trade, reason = self.risk_manager.can_open_trade(len(positions))
            if not can_trade:
                rt.status = "paused_risk"
                rt.last_error = reason
                continue

            magic = self._magic_for(cfg.id)
            if any(p.magic == magic and p.symbol == cfg.symbol for p in positions):
                rt.last_signal = "HOLD (Position Open)"
                continue

            candles = self.bridge.get_candles(cfg.symbol, cfg.timeframe, count=100)
            if len(candles) < 30:
                continue

            last_closed_time = candles[-2].time
            if self._last_candle_time.get(cfg.id) == last_closed_time:
                continue
            self._last_candle_time[cfg.id] = last_closed_time

            signal = self._evaluate_signal(cfg, candles)
            if signal is None:
                rt.last_signal = "FLAT"
                continue

            tick = self.bridge.get_tick(cfg.symbol)
            pip_size = tick.point * (10 if tick.digits in (3, 5) else 1)
            entry = tick.ask if signal == OrderSide.BUY else tick.bid
            if signal == OrderSide.BUY:
                sl = round(entry - cfg.sl_pips * pip_size, tick.digits)
                tp = round(entry + cfg.tp_pips * pip_size, tick.digits)
            else:
                sl = round(entry + cfg.sl_pips * pip_size, tick.digits)
                tp = round(entry - cfg.tp_pips * pip_size, tick.digits)

            ok, msg, _ = self.bridge.place_market_order(
                PlaceOrderRequest(
                    symbol=cfg.symbol,
                    side=signal,
                    volume=cfg.volume,
                    sl=sl,
                    tp=tp,
                    comment=f"Bot:{cfg.id[:12]}",
                    magic=magic,
                )
            )
            if ok:
                rt.trades_executed += 1
                rt.last_signal = f"{signal.value} @ {entry}"
                rt.last_error = None
                self.log("success", cfg.name, msg)
                positions = self.bridge.get_positions()
            else:
                rt.last_error = msg
                self.log("error", cfg.name, msg)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_loop())

    async def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
