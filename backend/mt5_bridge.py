from __future__ import annotations

import math
import random
import threading
import time
from typing import Optional

from models import (
    AccountInfo,
    Candle,
    MT5Config,
    OrderSide,
    PlaceOrderRequest,
    PositionInfo,
    TickInfo,
)

try:
    import MetaTrader5 as mt5  # type: ignore

    MT5_AVAILABLE = True
except Exception:
    mt5 = None
    MT5_AVAILABLE = False


TIMEFRAME_MAP_MT5 = (
    {
        "M1": mt5.TIMEFRAME_M1,
        "M5": mt5.TIMEFRAME_M5,
        "M15": mt5.TIMEFRAME_M15,
        "H1": mt5.TIMEFRAME_H1,
        "H4": mt5.TIMEFRAME_H4,
    }
    if MT5_AVAILABLE
    else {}
)

TIMEFRAME_SECONDS = {
    "M1": 60,
    "M5": 300,
    "M15": 900,
    "H1": 3600,
    "H4": 14400,
}


class MarketSimulator:
    """Realistic local market & position simulator when MT5 terminal is unavailable or in Simulator mode."""

    BASE_SPECS = {
        "EURUSD": {"price": 1.08450, "digits": 5, "point": 0.00001, "spread": 12, "contract": 100000},
        "GBPUSD": {"price": 1.26820, "digits": 5, "point": 0.00001, "spread": 15, "contract": 100000},
        "USDJPY": {"price": 151.420, "digits": 3, "point": 0.001, "spread": 14, "contract": 100000},
        "XAUUSD": {"price": 2645.50, "digits": 2, "point": 0.01, "spread": 28, "contract": 100},
        "US30": {"price": 44120.0, "digits": 1, "point": 0.1, "spread": 25, "contract": 1},
        "NAS100": {"price": 21150.0, "digits": 1, "point": 0.1, "spread": 18, "contract": 1},
    }

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.balance = 100000.0
        self.leverage = 100
        self._next_ticket = 900100
        self._prices: dict[str, float] = {k: v["price"] for k, v in self.BASE_SPECS.items()}
        self._positions: dict[int, PositionInfo] = {}
        self._candles: dict[tuple[str, str], list[Candle]] = {}
        self._last_tick_update = 0.0

    def _spec(self, symbol: str) -> dict:
        if symbol not in self.BASE_SPECS:
            self.BASE_SPECS[symbol] = {"price": 100.0, "digits": 2, "point": 0.01, "spread": 15, "contract": 100}
            self._prices[symbol] = 100.0
        return self.BASE_SPECS[symbol]

    def step_prices(self) -> None:
        now = time.time()
        with self._lock:
            if now - self._last_tick_update < 0.35:
                return
            self._last_tick_update = now
            for sym, spec in self.BASE_SPECS.items():
                p = self._prices[sym]
                vol = p * 0.00018
                p = max(spec["point"] * 10, p + random.gauss(0, vol))
                self._prices[sym] = round(p, spec["digits"])

            for pos in self._positions.values():
                self._recalc_pos_locked(pos)

    def _recalc_pos_locked(self, pos: PositionInfo) -> None:
        spec = self._spec(pos.symbol)
        bid = self._prices[pos.symbol]
        ask = round(bid + spec["spread"] * spec["point"], spec["digits"])
        cur = bid if pos.side == OrderSide.BUY else ask
        pos.current_price = cur
        diff = (cur - pos.open_price) if pos.side == OrderSide.BUY else (pos.open_price - cur)
        if pos.symbol.endswith("JPY"):
            pnl = (diff * pos.volume * spec["contract"]) / max(cur, 1.0)
        else:
            pnl = diff * pos.volume * spec["contract"]
        pos.profit = round(pnl, 2)
        if pos.sl > 0:
            sl_diff = (pos.sl - pos.open_price) if pos.side == OrderSide.BUY else (pos.open_price - pos.sl)
            sl_pnl = (sl_diff * pos.volume * spec["contract"]) / max(cur, 1.0) if pos.symbol.endswith("JPY") else sl_diff * pos.volume * spec["contract"]
            pos.sl_usd = round(sl_pnl, 2)
        else:
            pos.sl_usd = 0.0
        if pos.tp > 0:
            tp_diff = (pos.tp - pos.open_price) if pos.side == OrderSide.BUY else (pos.open_price - pos.tp)
            tp_pnl = (tp_diff * pos.volume * spec["contract"]) / max(cur, 1.0) if pos.symbol.endswith("JPY") else tp_diff * pos.volume * spec["contract"]
            pos.tp_usd = round(tp_pnl, 2)
        else:
            pos.tp_usd = 0.0

    def get_tick(self, symbol: str) -> TickInfo:
        self.step_prices()
        with self._lock:
            spec = self._spec(symbol)
            bid = self._prices[symbol]
            ask = round(bid + spec["spread"] * spec["point"], spec["digits"])
            return TickInfo(
                symbol=symbol,
                bid=bid,
                ask=ask,
                spread_points=float(spec["spread"]),
                digits=spec["digits"],
                point=spec["point"],
                time=int(time.time()),
            )

    def get_candles(self, symbol: str, timeframe: str, count: int = 120) -> list[Candle]:
        self.step_prices()
        tf_sec = TIMEFRAME_SECONDS.get(timeframe, 300)
        key = (symbol, timeframe)
        with self._lock:
            spec = self._spec(symbol)
            cur_price = self._prices[symbol]
            if key not in self._candles:
                candles: list[Candle] = []
                now_bucket = int(time.time() // tf_sec) * tf_sec
                p = cur_price
                series: list[float] = []
                for _ in range(count):
                    series.append(p)
                    p = max(spec["point"] * 10, p - random.gauss(0, cur_price * 0.0007))
                series.reverse()
                for idx, close_p in enumerate(series):
                    open_p = series[idx - 1] if idx > 0 else close_p
                    wick = cur_price * 0.00045
                    high_p = max(open_p, close_p) + abs(random.gauss(0, wick))
                    low_p = min(open_p, close_p) - abs(random.gauss(0, wick))
                    candles.append(
                        Candle(
                            time=now_bucket - (count - 1 - idx) * tf_sec,
                            open=round(open_p, spec["digits"]),
                            high=round(high_p, spec["digits"]),
                            low=round(low_p, spec["digits"]),
                            close=round(close_p, spec["digits"]),
                            volume=random.randint(40, 350),
                        )
                    )
                self._candles[key] = candles

            candles = self._candles[key]
            now_bucket = int(time.time() // tf_sec) * tf_sec
            last = candles[-1]
            if now_bucket > last.time:
                candles.append(
                    Candle(
                        time=now_bucket,
                        open=last.close,
                        high=max(last.close, cur_price),
                        low=min(last.close, cur_price),
                        close=cur_price,
                        volume=1,
                    )
                )
                if len(candles) > max(count, 200):
                    del candles[0]
            else:
                last.close = cur_price
                last.high = max(last.high, cur_price)
                last.low = min(last.low, cur_price)
                last.volume += 1
            return [c.model_copy() for c in candles[-count:]]

    def get_positions(self) -> list[PositionInfo]:
        self.step_prices()
        with self._lock:
            return [p.model_copy() for p in self._positions.values()]

    def get_account(self) -> AccountInfo:
        self.step_prices()
        with self._lock:
            floating = round(sum(p.profit for p in self._positions.values()), 2)
            equity = round(self.balance + floating, 2)
            margin = round(sum(p.volume * 1000.0 for p in self._positions.values()), 2)
            free_margin = round(equity - margin, 2)
            margin_level = round((equity / margin * 100.0) if margin > 0 else 0.0, 2)
            return AccountInfo(
                connected=True,
                mode="simulator",
                login=88001234,
                server="PropFirm-Simulator-Demo",
                currency="USD",
                balance=round(self.balance, 2),
                equity=equity,
                margin=margin,
                free_margin=free_margin,
                margin_level=margin_level,
                floating_pnl=floating,
                leverage=self.leverage,
                trade_allowed=True,
            )

    def place_order(self, req: PlaceOrderRequest) -> PositionInfo:
        tick = self.get_tick(req.symbol)
        with self._lock:
            ticket = self._next_ticket
            self._next_ticket += 1
            entry = tick.ask if req.side == OrderSide.BUY else tick.bid
            pos = PositionInfo(
                ticket=ticket,
                symbol=req.symbol,
                side=req.side,
                volume=req.volume,
                open_price=entry,
                current_price=entry,
                sl=req.sl or 0.0,
                tp=req.tp or 0.0,
                profit=0.0,
                comment=req.comment,
                open_time=int(time.time()),
                magic=req.magic,
            )
            self._recalc_pos_locked(pos)
            self._positions[ticket] = pos
            return pos.model_copy()

    def close_position(self, ticket: int) -> Optional[PositionInfo]:
        self.step_prices()
        with self._lock:
            pos = self._positions.pop(ticket, None)
            if not pos:
                return None
            self.balance = round(self.balance + pos.profit, 2)
            return pos

    def modify_position(self, ticket: int, sl: Optional[float], tp: Optional[float]) -> Optional[PositionInfo]:
        with self._lock:
            pos = self._positions.get(ticket)
            if not pos:
                return None
            if sl is not None:
                pos.sl = sl
            if tp is not None:
                pos.tp = tp
            return pos.model_copy()

    def adjust_balance(self, delta: float) -> float:
        with self._lock:
            self.balance = round(max(0.0, self.balance + delta), 2)
            return self.balance


class MT5Bridge:
    """Unified bridge to local MetaTrader 5 terminal with automatic or manual Simulator fallback."""

    def __init__(self, cfg: MT5Config) -> None:
        self.cfg = cfg
        self.sim = MarketSimulator()
        self._mt5_connected = False
        self._last_error: Optional[str] = None
        self._lock = threading.Lock()

    def connect(self, cfg: Optional[MT5Config] = None) -> tuple[bool, str]:
        if cfg is not None:
            self.cfg = cfg

        if self.cfg.mode == "simulator":
            self._mt5_connected = False
            self._last_error = None
            return True, "Running in local Simulator mode"

        if not MT5_AVAILABLE:
            self._mt5_connected = False
            self._last_error = "MetaTrader5 package not available"
            if self.cfg.mode == "auto":
                return True, "MetaTrader5 package unavailable; using Simulator fallback"
            return False, self._last_error

        with self._lock:
            kwargs: dict = {}
            if self.cfg.terminal_path:
                kwargs["path"] = self.cfg.terminal_path
            if self.cfg.login:
                kwargs["login"] = int(self.cfg.login)
            if self.cfg.password:
                kwargs["password"] = self.cfg.password
            if self.cfg.server:
                kwargs["server"] = self.cfg.server

            ok = mt5.initialize(**kwargs) if kwargs else mt5.initialize()
            if not ok:
                err = mt5.last_error()
                self._mt5_connected = False
                self._last_error = f"MT5 initialize failed: {err}"
                if self.cfg.mode == "auto":
                    return True, f"MT5 terminal not running ({err}); using Simulator fallback"
                return False, self._last_error

            info = mt5.account_info()
            if info is None:
                err = mt5.last_error()
                self._mt5_connected = False
                self._last_error = f"MT5 account_info failed: {err}"
                if self.cfg.mode == "auto":
                    return True, f"MT5 account not logged in ({err}); using Simulator fallback"
                return False, self._last_error

            self._mt5_connected = True
            self._last_error = None
            return True, f"Connected to MT5 ({info.login} @ {info.server})"

    @property
    def is_live_mt5(self) -> bool:
        return self._mt5_connected and self.cfg.mode != "simulator"

    def get_account_info(self) -> AccountInfo:
        if not self.is_live_mt5:
            acc = self.sim.get_account()
            acc.error = self._last_error
            return acc

        info = mt5.account_info()
        term = mt5.terminal_info()
        if info is None:
            self._mt5_connected = False
            self._last_error = f"Lost MT5 connection: {mt5.last_error()}"
            acc = self.sim.get_account()
            acc.connected = False
            acc.error = self._last_error
            return acc

        return AccountInfo(
            connected=True,
            mode="mt5",
            login=info.login,
            server=info.server,
            currency=info.currency,
            balance=round(info.balance, 2),
            equity=round(info.equity, 2),
            margin=round(info.margin, 2),
            free_margin=round(info.margin_free, 2),
            margin_level=round(info.margin_level, 2),
            floating_pnl=round(info.profit, 2),
            leverage=info.leverage,
            trade_allowed=bool(term.trade_allowed) if term else True,
        )

    def get_tick(self, symbol: str) -> TickInfo:
        if not self.is_live_mt5:
            return self.sim.get_tick(symbol)

        mt5.symbol_select(symbol, True)
        tick = mt5.symbol_info_tick(symbol)
        sinfo = mt5.symbol_info(symbol)
        if tick is None or sinfo is None:
            return self.sim.get_tick(symbol)
        spread_pts = (tick.ask - tick.bid) / sinfo.point if sinfo.point > 0 else 0.0
        return TickInfo(
            symbol=symbol,
            bid=tick.bid,
            ask=tick.ask,
            spread_points=round(spread_pts, 1),
            digits=sinfo.digits,
            point=sinfo.point,
            time=int(tick.time),
        )

    def get_candles(self, symbol: str, timeframe: str = "M5", count: int = 120) -> list[Candle]:
        if not self.is_live_mt5:
            return self.sim.get_candles(symbol, timeframe, count)

        mt5.symbol_select(symbol, True)
        tf = TIMEFRAME_MAP_MT5.get(timeframe, mt5.TIMEFRAME_M5)
        rates = mt5.copy_rates_from_pos(symbol, tf, 0, count)
        if rates is None or len(rates) == 0:
            return self.sim.get_candles(symbol, timeframe, count)

        return [
            Candle(
                time=int(r["time"]),
                open=float(r["open"]),
                high=float(r["high"]),
                low=float(r["low"]),
                close=float(r["close"]),
                volume=int(r["tick_volume"]),
            )
            for r in rates
        ]

    def get_positions(self) -> list[PositionInfo]:
        if not self.is_live_mt5:
            return self.sim.get_positions()

        positions = mt5.positions_get()
        if positions is None:
            return []

        result: list[PositionInfo] = []
        for p in positions:
            side = OrderSide.BUY if p.type == mt5.POSITION_TYPE_BUY else OrderSide.SELL
            otype = mt5.ORDER_TYPE_BUY if side == OrderSide.BUY else mt5.ORDER_TYPE_SELL
            sl_usd = 0.0
            tp_usd = 0.0
            if p.sl > 0:
                val = mt5.order_calc_profit(otype, p.symbol, float(p.volume), float(p.price_open), float(p.sl))
                if val is not None:
                    sl_usd = round(float(val), 2)
            if p.tp > 0:
                val = mt5.order_calc_profit(otype, p.symbol, float(p.volume), float(p.price_open), float(p.tp))
                if val is not None:
                    tp_usd = round(float(val), 2)
            result.append(
                PositionInfo(
                    ticket=int(p.ticket),
                    symbol=p.symbol,
                    side=side,
                    volume=float(p.volume),
                    open_price=float(p.price_open),
                    current_price=float(p.price_current),
                    sl=float(p.sl),
                    tp=float(p.tp),
                    sl_usd=sl_usd,
                    tp_usd=tp_usd,
                    profit=round(float(p.profit), 2),
                    swap=round(float(p.swap), 2),
                    comment=str(p.comment or ""),
                    open_time=int(p.time),
                    magic=int(p.magic),
                )
            )
        return result

    def _filling_mode(self, symbol_info) -> int:
        filling = getattr(symbol_info, "filling_mode", 0)
        if filling & 1:
            return mt5.ORDER_FILLING_FOK
        if filling & 2:
            return mt5.ORDER_FILLING_IOC
        return mt5.ORDER_FILLING_RETURN

    def place_market_order(self, req: PlaceOrderRequest) -> tuple[bool, str, Optional[PositionInfo]]:
        if not self.is_live_mt5:
            pos = self.sim.place_order(req)
            return True, f"[SIM] Opened {req.side.value} {req.volume} {req.symbol} @ {pos.open_price}", pos

        mt5.symbol_select(req.symbol, True)
        sinfo = mt5.symbol_info(req.symbol)
        tick = mt5.symbol_info_tick(req.symbol)
        if sinfo is None or tick is None:
            return False, f"Symbol {req.symbol} not available in MT5", None

        order_type = mt5.ORDER_TYPE_BUY if req.side == OrderSide.BUY else mt5.ORDER_TYPE_SELL
        price = tick.ask if req.side == OrderSide.BUY else tick.bid
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": req.symbol,
            "volume": float(req.volume),
            "type": order_type,
            "price": price,
            "sl": float(req.sl or 0.0),
            "tp": float(req.tp or 0.0),
            "deviation": 20,
            "magic": req.magic,
            "comment": req.comment[:31],
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(sinfo),
        }
        res = mt5.order_send(request)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            code = getattr(res, "retcode", "None")
            comment = getattr(res, "comment", mt5.last_error())
            return False, f"MT5 order_send failed ({code}): {comment}", None

        return True, f"Opened {req.side.value} {req.volume} {req.symbol} @ {res.price}", None

    def close_position(self, ticket: int) -> tuple[bool, str]:
        if not self.is_live_mt5:
            pos = self.sim.close_position(ticket)
            if not pos:
                return False, f"Simulated ticket {ticket} not found"
            return True, f"[SIM] Closed #{ticket} ({pos.symbol}) P&L: {pos.profit:+.2f}"

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return False, f"MT5 position #{ticket} not found"
        p = positions[0]
        sinfo = mt5.symbol_info(p.symbol)
        tick = mt5.symbol_info_tick(p.symbol)
        if sinfo is None or tick is None:
            return False, f"Symbol {p.symbol} tick unavailable"

        close_type = mt5.ORDER_TYPE_SELL if p.type == mt5.POSITION_TYPE_BUY else mt5.ORDER_TYPE_BUY
        price = tick.bid if p.type == mt5.POSITION_TYPE_BUY else tick.ask
        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": p.symbol,
            "volume": float(p.volume),
            "type": close_type,
            "position": int(p.ticket),
            "price": price,
            "deviation": 20,
            "magic": int(p.magic),
            "comment": "Close by App",
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": self._filling_mode(sinfo),
        }
        res = mt5.order_send(request)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            code = getattr(res, "retcode", "None")
            comment = getattr(res, "comment", mt5.last_error())
            return False, f"Close #{ticket} failed ({code}): {comment}"
        return True, f"Closed #{ticket} ({p.symbol}) P&L: {p.profit:+.2f}"

    def modify_position(self, ticket: int, sl: Optional[float], tp: Optional[float]) -> tuple[bool, str]:
        if not self.is_live_mt5:
            pos = self.sim.modify_position(ticket, sl, tp)
            if not pos:
                return False, f"Simulated ticket {ticket} not found"
            return True, f"[SIM] Modified #{ticket} SL={pos.sl} TP={pos.tp}"

        positions = mt5.positions_get(ticket=ticket)
        if not positions:
            return False, f"MT5 position #{ticket} not found"
        p = positions[0]
        new_sl = float(p.sl if sl is None else sl)
        new_tp = float(p.tp if tp is None else tp)
        request = {
            "action": mt5.TRADE_ACTION_SLTP,
            "symbol": p.symbol,
            "position": int(p.ticket),
            "sl": new_sl,
            "tp": new_tp,
        }
        res = mt5.order_send(request)
        if res is None or res.retcode != mt5.TRADE_RETCODE_DONE:
            code = getattr(res, "retcode", "None")
            comment = getattr(res, "comment", mt5.last_error())
            return False, f"Modify #{ticket} failed ({code}): {comment}"
        return True, f"Modified #{ticket} SL={new_sl} TP={new_tp}"

    def close_all_positions(self) -> list[str]:
        results: list[str] = []
        for pos in self.get_positions():
            ok, msg = self.close_position(pos.ticket)
            results.append(msg)
        if self.is_live_mt5:
            orders = mt5.orders_get() or []
            for o in orders:
                mt5.order_send({"action": mt5.TRADE_ACTION_REMOVE, "order": int(o.ticket)})
        return results

    def calculate_lot_by_risk(self, symbol: str, risk_usd: float, sl_pips: float) -> float:
        if sl_pips <= 0 or risk_usd <= 0:
            return 0.01
        if self.is_live_mt5:
            sinfo = mt5.symbol_info(symbol)
            if sinfo and sinfo.trade_tick_value > 0 and sinfo.point > 0:
                pip_size = sinfo.point * (10 if sinfo.digits in (3, 5) else 1)
                pip_value_per_lot = sinfo.trade_tick_value * (pip_size / sinfo.point)
                raw = risk_usd / (sl_pips * pip_value_per_lot)
                step = sinfo.volume_step or 0.01
                vol = math.floor(raw / step) * step
                return round(max(sinfo.volume_min, min(sinfo.volume_max, vol)), 2)
        # Standard FX/Gold approximation for simulator
        pip_value = 10.0 if symbol != "US30" and symbol != "NAS100" else 1.0
        vol = math.floor((risk_usd / (sl_pips * pip_value)) / 0.01) * 0.01
        return round(max(0.01, min(50.0, vol)), 2)
