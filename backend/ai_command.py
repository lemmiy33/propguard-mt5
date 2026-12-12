from __future__ import annotations

import re
from typing import Callable, Optional

from models import OrderSide, PlaceOrderRequest, PositionInfo
from mt5_bridge import MT5Bridge
from risk_manager import PropFirmRiskManager


KNOWN_SYMBOLS = ("XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "US30", "NAS100")


def _extract_symbol(text: str) -> Optional[str]:
    up = text.upper()
    for sym in KNOWN_SYMBOLS:
        if sym in up:
            return sym
    if "GOLD" in up:
        return "XAUUSD"
    return None


def handle_ai_command(
    prompt: str,
    dry_run: bool,
    bridge: MT5Bridge,
    risk_manager: PropFirmRiskManager,
    log_fn: Callable[[str, str, str], None],
) -> dict:
    raw = prompt.strip()
    low = raw.lower()
    if not raw:
        return {"ok": False, "requires_confirm": False, "reply": "Please enter a command.", "actions": []}

    positions = bridge.get_positions()
    target_sym = _extract_symbol(raw)
    filtered = [p for p in positions if (not target_sym or p.symbol.upper() == target_sym)]

    # 1. Breakeven SL on all / filtered positions
    if "breakeven" in low or "break even" in low or re.search(r"\bbe\b", low):
        if not filtered:
            return {"ok": False, "requires_confirm": False, "reply": "No matching open positions found.", "actions": []}
        actions = [f"Move SL to entry ({p.open_price}) on #{p.ticket} {p.symbol}" for p in filtered]
        if dry_run:
            return {
                "ok": True,
                "requires_confirm": True,
                "summary": f"Move SL to Breakeven on {len(filtered)} position(s)",
                "actions": actions,
                "reply": f"Ready to move SL to breakeven on {len(filtered)} position(s).",
            }
        results = []
        for p in filtered:
            ok, msg = bridge.modify_position(p.ticket, sl=p.open_price, tp=None)
            results.append(msg)
        log_fn("success", "AICommand", f"Breakeven applied to {len(filtered)} position(s).")
        return {"ok": True, "requires_confirm": False, "reply": f"Done: {len(results)} position(s) moved to breakeven.", "actions": results}

    # 2. Set TP and/or SL on positions (e.g. "set tp to all my positions to 3799.92")
    if any(k in low for k in ("set", "move", "change", "update", "modify")) and (
        "tp" in low or "take profit" in low or "sl" in low or "stop loss" in low
    ):
        tp_match = re.search(r"(?:tp|take\s*profit)\D{0,25}?(\d+(?:\.\d+)?)", low)
        sl_match = re.search(r"(?:sl|stop\s*loss)\D{0,25}?(\d+(?:\.\d+)?)", low)
        # Fallback if user wrote "set tp to all my positions to 3799.92" (where number is at the end)
        nums = re.findall(r"\b(\d+(?:\.\d+)?)\b", low)
        tp_val: Optional[float] = float(tp_match.group(1)) if tp_match else None
        sl_val: Optional[float] = float(sl_match.group(1)) if sl_match else None

        if tp_val is None and ("tp" in low or "take profit" in low) and nums and not ("sl" in low or "stop loss" in low):
            tp_val = float(nums[-1])
        if sl_val is None and ("sl" in low or "stop loss" in low) and nums and not ("tp" in low or "take profit" in low):
            sl_val = float(nums[-1])

        if tp_val is None and sl_val is None:
            return {
                "ok": False,
                "requires_confirm": False,
                "reply": "Could not find a price number for TP or SL. Example: 'set tp to all my positions to 3799.92'",
                "actions": [],
            }

        # Specific ticket if mentioned
        ticket_match = re.search(r"#?(\d{5,})", low)
        if ticket_match and "all" not in low:
            t_id = int(ticket_match.group(1))
            filtered = [p for p in positions if p.ticket == t_id]

        if not filtered:
            return {"ok": False, "requires_confirm": False, "reply": "No matching open positions found.", "actions": []}

        parts = []
        if tp_val is not None:
            parts.append(f"TP={tp_val}")
        if sl_val is not None:
            parts.append(f"SL={sl_val}")
        desc = ", ".join(parts)
        actions = [f"Set {desc} on #{p.ticket} {p.symbol} ({p.side} {p.volume})" for p in filtered]

        if dry_run:
            return {
                "ok": True,
                "requires_confirm": True,
                "summary": f"Update {desc} on {len(filtered)} open position(s)",
                "actions": actions,
                "reply": f"Ready to set {desc} on {len(filtered)} position(s).",
            }

        results = []
        ok_count = 0
        for p in filtered:
            ok, msg = bridge.modify_position(p.ticket, sl=sl_val, tp=tp_val)
            if ok:
                ok_count += 1
            results.append(msg)
        log_fn("success" if ok_count else "error", "AICommand", f"Updated {desc} on {ok_count}/{len(filtered)} positions.")
        return {
            "ok": ok_count > 0,
            "requires_confirm": False,
            "reply": f"Updated {desc} on {ok_count}/{len(filtered)} position(s).",
            "actions": results,
        }

    # 3. Close positions ("close all", "close profitable", "close xauusd")
    if "close" in low or "flatten" in low:
        if "profit" in low or "winning" in low or "green" in low:
            filtered = [p for p in filtered if p.profit > 0]
        elif "loss" in low or "losing" in low or "red" in low:
            filtered = [p for p in filtered if p.profit < 0]

        if not filtered:
            return {"ok": False, "requires_confirm": False, "reply": "No matching open positions to close.", "actions": []}

        total_pnl = sum(p.profit for p in filtered)
        actions = [f"Close #{p.ticket} {p.symbol} ({p.side} {p.volume}, P&L ${p.profit:+.2f})" for p in filtered]
        if dry_run:
            return {
                "ok": True,
                "requires_confirm": True,
                "summary": f"Close {len(filtered)} position(s) (Est. P&L ${total_pnl:+.2f})",
                "actions": actions,
                "reply": f"Ready to close {len(filtered)} position(s).",
            }

        results = []
        for p in filtered:
            _, msg = bridge.close_position(p.ticket)
            results.append(msg)
        log_fn("warning", "AICommand", f"Closed {len(filtered)} position(s) via AI prompt.")
        return {"ok": True, "requires_confirm": False, "reply": f"Closed {len(filtered)} position(s).", "actions": results}

    # 4. Market order ("buy 0.01 xauusd sl 3765 tp 3795")
    if low.startswith("buy") or low.startswith("sell"):
        side = OrderSide.BUY if low.startswith("buy") else OrderSide.SELL
        sym = target_sym or "XAUUSD"
        vol_match = re.search(r"\b(0\.\d+|[1-9]\d*(?:\.\d+)?)\b", low)
        vol = float(vol_match.group(1)) if vol_match else 0.01
        sl_match = re.search(r"sl\D{0,10}?(\d+(?:\.\d+)?)", low)
        tp_match = re.search(r"tp\D{0,10}?(\d+(?:\.\d+)?)", low)
        sl = float(sl_match.group(1)) if sl_match else 0.0
        tp = float(tp_match.group(1)) if tp_match else 0.0

        if dry_run:
            return {
                "ok": True,
                "requires_confirm": True,
                "summary": f"Open {side.value} {vol} {sym} (SL={sl or 'None'}, TP={tp or 'None'})",
                "actions": [f"Market {side.value} {vol} {sym} with SL={sl} TP={tp}"],
                "reply": f"Ready to place {side.value} {vol} {sym}.",
            }

        can_trade, reason = risk_manager.can_open_trade(len(positions))
        if not can_trade:
            return {"ok": False, "requires_confirm": False, "reply": f"Blocked by PropGuard: {reason}", "actions": []}

        ok, msg, _ = bridge.place_market_order(
            PlaceOrderRequest(symbol=sym, side=side, volume=vol, sl=sl, tp=tp, comment="AI Chat")
        )
        log_fn("success" if ok else "error", "AICommand", msg)
        return {"ok": ok, "requires_confirm": False, "reply": msg, "actions": [msg]}

    # 5. Read-only status / summary query
    acc = bridge.get_account_info()
    risk = risk_manager.evaluate(acc, positions)
    total_tp = sum(p.tp_usd for p in positions)
    total_sl = sum(p.sl_usd for p in positions)
    return {
        "ok": True,
        "requires_confirm": False,
        "reply": (
            f"Account Equity: ${acc.equity:,.2f} | Open: {len(positions)} | "
            f"Total TP: ${total_tp:+,.2f} | Total SL: ${total_sl:+,.2f} | "
            f"Daily Buffer Left: ${risk.remaining_daily_buffer_usd:,.2f}. "
            "Try: 'set tp to all my positions to 3799.92', 'move sl to breakeven', or 'close profitable'."
        ),
        "actions": [],
    }
