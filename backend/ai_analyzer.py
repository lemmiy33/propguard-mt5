from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Literal

from models import AccountInfo, Candle, PropFirmRules, RiskStatus, TickInfo
from strategy_engine import compute_ema, compute_rsi


def compute_atr(candles: list[Candle], period: int = 14) -> float:
    if len(candles) < period + 1:
        return 0.0
    trs: list[float] = []
    for i in range(-period, 0):
        cur = candles[i]
        prev_close = candles[i - 1].close
        tr = max(
            cur.high - cur.low,
            abs(cur.high - prev_close),
            abs(cur.low - prev_close),
        )
        trs.append(tr)
    return sum(trs) / len(trs)


def analyze_market(
    symbol: str,
    timeframe: str,
    candles: list[Candle],
    tick: TickInfo,
    account: AccountInfo,
    risk: RiskStatus,
    rules: PropFirmRules,
    recommended_lot: float,
) -> dict:
    if len(candles) < 30:
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "bias": "NEUTRAL",
            "confidence": 50,
            "summary": "Waiting for sufficient market candles to run AI analysis.",
            "signals": [],
            "setup": None,
            "coach_note": "Keep risk at or below 0.5% per trade.",
            "generated_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
        }

    closes = [c.close for c in candles]
    ema9 = compute_ema(closes, 9)
    ema21 = compute_ema(closes, 21)
    ema50 = compute_ema(closes, 50)
    rsi = compute_rsi(closes, 14)
    atr = compute_atr(candles, 14)

    pip_size = tick.point * (10 if tick.digits in (3, 5) else 1)
    atr_pips = round(atr / pip_size, 1) if pip_size > 0 else 0.0
    spread_pips = round((tick.ask - tick.bid) / pip_size, 1) if pip_size > 0 else 0.0

    last_close = closes[-1]
    score = 0  # positive = bullish, negative = bearish
    signals: list[str] = []

    if ema9[-1] > ema21[-1]:
        score += 20
        signals.append("EMA 9 above EMA 21 (short-term bullish momentum)")
    else:
        score -= 20
        signals.append("EMA 9 below EMA 21 (short-term bearish momentum)")

    if ema21[-1] > ema50[-1]:
        score += 15
        signals.append("EMA 21 above EMA 50 (higher-timeframe uptrend)")
    else:
        score -= 15
        signals.append("EMA 21 below EMA 50 (higher-timeframe downtrend)")

    if last_close > ema21[-1]:
        score += 10
    else:
        score -= 10

    if rsi >= 68:
        score -= 10
        signals.append(f"RSI(14) at {rsi:.1f} — overbought zone, watch for pullback")
    elif rsi <= 32:
        score += 10
        signals.append(f"RSI(14) at {rsi:.1f} — oversold zone, watch for bounce")
    elif rsi > 52:
        score += 12
        signals.append(f"RSI(14) at {rsi:.1f} — healthy bullish momentum")
    elif rsi < 48:
        score -= 12
        signals.append(f"RSI(14) at {rsi:.1f} — bearish momentum")
    else:
        signals.append(f"RSI(14) at {rsi:.1f} — neutral range")

    # Recent structure breakout check
    recent_high = max(c.high for c in candles[-15:-1])
    recent_low = min(c.low for c in candles[-15:-1])
    if last_close > recent_high:
        score += 15
        signals.append("Price breaking above 14-bar swing high")
    elif last_close < recent_low:
        score -= 15
        signals.append("Price breaking below 14-bar swing low")

    bias: Literal["BULLISH", "BEARISH", "NEUTRAL"] = "NEUTRAL"
    if score >= 18:
        bias = "BULLISH"
    elif score <= -18:
        bias = "BEARISH"

    confidence = min(94, max(52, 50 + abs(score)))

    # Suggest ATR-based SL/TP
    sl_pips = max(10.0, round(atr_pips * 1.4, 1)) if atr_pips > 0 else 20.0
    tp_pips = round(sl_pips * 2.0, 1)

    setup = None
    if bias != "NEUTRAL":
        side = "BUY" if bias == "BULLISH" else "SELL"
        entry = tick.ask if side == "BUY" else tick.bid
        sl_price = (
            round(entry - sl_pips * pip_size, tick.digits)
            if side == "BUY"
            else round(entry + sl_pips * pip_size, tick.digits)
        )
        tp_price = (
            round(entry + tp_pips * pip_size, tick.digits)
            if side == "BUY"
            else round(entry - tp_pips * pip_size, tick.digits)
        )
        setup = {
            "side": side,
            "entry": entry,
            "sl_pips": sl_pips,
            "tp_pips": tp_pips,
            "sl_price": sl_price,
            "tp_price": tp_price,
            "rr": "1:2.0",
            "safe_lot": recommended_lot,
        }

    # Prop-firm coach note
    target_pct = (
        rules.phase1_target_pct
        if rules.current_phase == "Phase 1"
        else rules.phase2_target_pct
    )
    target_usd = rules.account_size * (target_pct / 100.0)
    profit_so_far = account.equity - rules.account_size
    to_target = max(0.0, target_usd - profit_so_far)

    if risk.is_locked_out:
        coach_note = "Trading is LOCKED OUT for daily drawdown protection. Review your trades before unlocking."
    elif risk.remaining_daily_buffer_pct < 1.0:
        coach_note = (
            f"Caution: Only {risk.remaining_daily_buffer_pct:.2f}% (${risk.remaining_daily_buffer_usd:.2f}) "
            "daily buffer left before PropGuard lockout. Reduce lot size or stand aside."
        )
    elif spread_pips > max(3.5, atr_pips * 0.35):
        coach_note = f"Spread ({spread_pips}p) is wide relative to ATR ({atr_pips}p). Wait for tighter liquidity."
    else:
        coach_note = (
            f"{rules.firm_name} {rules.current_phase}: ${to_target:.2f} away from {target_pct:.0f}% target. "
            f"Daily buffer ${risk.remaining_daily_buffer_usd:.2f} healthy — stick to ≤0.5% risk."
        )

    summary = (
        f"{symbol} ({timeframe}) shows a {bias} bias ({confidence}% confidence) with "
        f"RSI {rsi:.1f} and ATR {atr_pips} pips."
    )

    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "bias": bias,
        "confidence": confidence,
        "rsi": round(rsi, 1),
        "atr_pips": atr_pips,
        "spread_pips": spread_pips,
        "summary": summary,
        "signals": signals,
        "setup": setup,
        "coach_note": coach_note,
        "generated_at": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
    }


def _cluster_levels(levels: list[float], tolerance: float) -> list[float]:
    if not levels:
        return []
    sorted_lvls = sorted(levels)
    clusters: list[list[float]] = [[sorted_lvls[0]]]
    for lvl in sorted_lvls[1:]:
        if abs(lvl - (sum(clusters[-1]) / len(clusters[-1]))) <= tolerance:
            clusters[-1].append(lvl)
        else:
            clusters.append([lvl])
    # Rank by number of touches (strongest S/R first)
    clusters.sort(key=len, reverse=True)
    return [sum(c) / len(c) for c in clusters]


def compute_chart_overlays(
    candles: list[Candle],
    h4_candles: list[Candle],
    digits: int,
) -> dict:
    """Compute Support/Resistance levels, AI trendline, and 1-week (42-bar) H4 forecast."""
    if len(candles) < 20:
        return {"sr_levels": [], "trendline": [], "forecast_h4": []}

    atr = compute_atr(candles, 14) or (candles[-1].high - candles[-1].low) or 0.001
    tol = max(atr * 0.45, MathPow10(digits))
    last_close = candles[-1].close

    swing_highs: list[tuple[int, float]] = []
    swing_lows: list[tuple[int, float]] = []
    win = 3
    for i in range(win, len(candles) - win):
        hi = candles[i].high
        lo = candles[i].low
        if all(hi >= candles[j].high for j in range(i - win, i + win + 1) if j != i):
            swing_highs.append((candles[i].time, hi))
        if all(lo <= candles[j].low for j in range(i - win, i + win + 1) if j != i):
            swing_lows.append((candles[i].time, lo))

    res_candidates = _cluster_levels([p for _, p in swing_highs if p >= last_close - tol], tol)
    sup_candidates = _cluster_levels([p for _, p in swing_lows if p <= last_close + tol], tol)

    if not res_candidates:
        res_candidates = [max(c.high for c in candles[-30:])]
    if not sup_candidates:
        sup_candidates = [min(c.low for c in candles[-30:])]

    sr_levels: list[dict] = []
    for idx, price in enumerate(res_candidates[:2], start=1):
        sr_levels.append({"price": round(price, digits), "kind": "resistance", "label": f"R{idx}"})
    for idx, price in enumerate(sup_candidates[:2], start=1):
        sr_levels.append({"price": round(price, digits), "kind": "support", "label": f"S{idx}"})

    # Trendline: connect earliest major swing in last 60 bars to latest swing (or linear fit)
    closes = [c.close for c in candles]
    ema21 = compute_ema(closes, 21)
    uptrend = closes[-1] >= ema21[-1]
    pivots = swing_lows if uptrend else swing_highs
    trendline: list[dict] = []
    if len(pivots) >= 2:
        p1 = pivots[max(0, len(pivots) - 4)]
        p2 = pivots[-1]
        if p2[0] > p1[0]:
            slope = (p2[1] - p1[1]) / (p2[0] - p1[0])
            end_t = candles[-1].time
            end_p = p2[1] + slope * (end_t - p2[0])
            trendline = [
                {"time": p1[0], "value": round(p1[1], digits)},
                {"time": end_t, "value": round(end_p, digits)},
            ]
    elif len(candles) >= 20:
        t1, p1 = candles[-20].time, candles[-20].close
        t2, p2 = candles[-1].time, candles[-1].close
        trendline = [
            {"time": t1, "value": round(p1, digits)},
            {"time": t2, "value": round(p2, digits)},
        ]

    # Fast-forward H4 1-week prediction (7 days * 6 H4 bars/day = 42 bars)
    forecast_h4: list[dict] = []
    src = h4_candles if len(h4_candles) >= 20 else candles
    if len(src) >= 15:
        h4_closes = [c.close for c in src]
        h4_ema9 = compute_ema(h4_closes, 9)
        h4_ema21 = compute_ema(h4_closes, 21)
        h4_rsi = compute_rsi(h4_closes, 14)
        h4_atr = compute_atr(src, 14) or atr

        # Drift per H4 bar from EMA spread + damped linear slope
        recent = h4_closes[-24:]
        n = len(recent)
        x_mean = (n - 1) / 2.0
        y_mean = sum(recent) / n
        num = sum((i - x_mean) * (recent[i] - y_mean) for i in range(n))
        den = sum((i - x_mean) ** 2 for i in range(n)) or 1.0
        raw_slope = num / den
        ema_bias = (h4_ema9[-1] - h4_ema21[-1]) / 18.0
        rsi_damping = 0.7 if (h4_rsi > 68 and raw_slope > 0) or (h4_rsi < 32 and raw_slope < 0) else 1.0
        step_drift = (raw_slope * 0.55 + ema_bias * 0.45) * rsi_damping
        # Cap per-bar drift so 1-week projection stays realistic
        max_step = h4_atr * 0.25
        step_drift = max(-max_step, min(max_step, step_drift))

        last_t = src[-1].time
        cur_p = src[-1].close
        h4_sec = 14400

        forecast_h4.append(
            {
                "time": last_t,
                "value": round(cur_p, digits),
                "upper": round(cur_p, digits),
                "lower": round(cur_p, digits),
            }
        )
        for k in range(1, 43):  # 42 * 4h = 168h = 7 days (1 week)
            # Add subtle cyclical swing wave around trend drift
            wave = math.sin(k * 0.45) * (h4_atr * 0.22)
            cur_p = max(MathPow10(digits), cur_p + step_drift * (0.985 ** k))
            mid = cur_p + wave
            band = h4_atr * math.sqrt(k) * 0.35
            forecast_h4.append(
                {
                    "time": last_t + k * h4_sec,
                    "value": round(mid, digits),
                    "upper": round(mid + band, digits),
                    "lower": round(max(MathPow10(digits), mid - band), digits),
                }
            )

    return {
        "sr_levels": sr_levels,
        "trendline": trendline,
        "forecast_h4": forecast_h4,
    }


def MathPow10(digits: int) -> float:
    return 10.0 ** (-digits)


def compute_mtf_supply_volume(
    tf_candles: dict[str, list[Candle]],
    digits: int,
) -> list[dict]:
    """Compute Supply Zone (bearish origin) and Volume profile for each timeframe."""
    rows: list[dict] = []
    for tf in ("M1", "M5", "M15", "H1", "H4"):
        candles = tf_candles.get(tf) or []
        if len(candles) < 10:
            continue

        vols = [max(0, c.volume) for c in candles[-20:]]
        avg_vol = sum(vols) / max(1, len(vols))
        last_vol = candles[-1].volume
        ratio = round(last_vol / avg_vol, 2) if avg_vol > 0 else 1.0
        vol_state = "HIGH" if ratio >= 1.25 else "LOW" if ratio <= 0.75 else "NORMAL"

        # Find strongest bearish rejection / swing high for Supply Zone
        supply_candle = None
        best_score = -1.0
        for i in range(max(1, len(candles) - 40), len(candles) - 1):
            c = candles[i]
            nxt = candles[i + 1]
            is_bear_move = nxt.close < c.low or c.close < c.open
            wick_top = c.high - max(c.open, c.close)
            body = abs(c.close - c.open)
            score = (c.volume / max(1.0, avg_vol)) + (wick_top / max(MathPow10(digits), body + wick_top))
            if is_bear_move and score > best_score:
                best_score = score
                supply_candle = c

        if supply_candle is None:
            supply_candle = max(candles[-25:], key=lambda x: x.high)

        s_high = round(supply_candle.high, digits)
        s_low = round(max(supply_candle.open, supply_candle.close), digits)
        if s_low >= s_high:
            s_low = round(min(supply_candle.open, supply_candle.close), digits)

        rows.append(
            {
                "timeframe": tf,
                "supply_low": s_low,
                "supply_high": s_high,
                "last_volume": last_vol,
                "avg_volume": int(round(avg_vol)),
                "volume_ratio": ratio,
                "volume_state": vol_state,
            }
        )
    return rows
