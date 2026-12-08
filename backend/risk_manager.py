from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

from config import save_config
from models import AccountInfo, AppConfig, PositionInfo, RiskConfig, RiskStatus
from mt5_bridge import MT5Bridge


class PropFirmRiskManager:
    """Enforces prop-firm daily drawdown limits, auto-close, and trading lockout."""

    def __init__(
        self,
        app_config: AppConfig,
        bridge: MT5Bridge,
        log_fn: Callable[[str, str, str], None],
        on_lockout: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.app_config = app_config
        self.bridge = bridge
        self.log = log_fn
        self.on_lockout = on_lockout

    @property
    def cfg(self) -> RiskConfig:
        return self.app_config.risk

    def _current_trading_day(self) -> str:
        now_utc = datetime.now(timezone.utc)
        # Shift by rollover hour so day flips at rollover_hour_utc
        shifted_ts = now_utc.timestamp() - (self.cfg.rollover_hour_utc * 3600)
        return datetime.fromtimestamp(shifted_ts, tz=timezone.utc).strftime("%Y-%m-%d")

    def evaluate(self, account: AccountInfo, positions: list[PositionInfo]) -> RiskStatus:
        changed = False
        if self.cfg.initial_account_balance is None or self.cfg.initial_account_balance <= 0:
            self.cfg.initial_account_balance = account.balance
            changed = True

        today = self._current_trading_day()
        if self.cfg.day_start_balance is None or self.cfg.day_start_balance <= 0:
            self.cfg.day_start_balance = account.balance
            self.cfg.last_rollover_date = today
            changed = True
        elif self.cfg.last_rollover_date != today:
            self.cfg.day_start_balance = max(account.balance, account.equity)
            self.cfg.last_rollover_date = today
            if self.cfg.is_locked_out:
                self.cfg.is_locked_out = False
                self.cfg.lockout_reason = None
                self.log("info", "RiskGuard", f"New trading day ({today}): day-start balance reset to ${self.cfg.day_start_balance:,.2f} & lockout cleared.")
            else:
                self.log("info", "RiskGuard", f"New trading day ({today}): day-start balance set to ${self.cfg.day_start_balance:,.2f}.")
            changed = True

        day_start = max(self.cfg.day_start_balance or account.balance, 1.0)
        initial_bal = max(self.cfg.initial_account_balance or account.balance, 1.0)

        daily_pnl = round(account.equity - day_start, 2)
        daily_pnl_pct = round((daily_pnl / day_start) * 100.0, 3)
        daily_dd_pct = round(max(0.0, -daily_pnl_pct), 3)

        max_daily_loss_usd = day_start * (self.cfg.daily_drawdown_limit_pct / 100.0)
        remaining_usd = round(max(0.0, max_daily_loss_usd + daily_pnl), 2)
        remaining_pct = round(max(0.0, self.cfg.daily_drawdown_limit_pct - daily_dd_pct), 3)

        overall_pnl = account.equity - initial_bal
        overall_dd_pct = round(max(0.0, (-overall_pnl / initial_bal) * 100.0), 3)

        # Check Daily Drawdown Breach
        if daily_dd_pct >= self.cfg.daily_drawdown_limit_pct:
            should_trigger = (not self.cfg.is_locked_out) or (
                self.cfg.auto_close_on_daily_limit and len(positions) > 0
            )
            if should_trigger:
                reason = (
                    f"Daily drawdown limit hit ({daily_dd_pct:.2f}% >= {self.cfg.daily_drawdown_limit_pct:.2f}%, "
                    f"Daily P&L: ${daily_pnl:+,.2f})"
                )
                self.log("error", "RiskGuard", f"BREACH: {reason}")
                if self.cfg.auto_close_on_daily_limit and len(positions) > 0:
                    closed_msgs = self.bridge.close_all_positions()
                    for m in closed_msgs:
                        self.log("warning", "RiskGuard", f"Auto-Close: {m}")
                if self.cfg.lockout_on_daily_limit and not self.cfg.is_locked_out:
                    self.cfg.is_locked_out = True
                    self.cfg.lockout_reason = reason
                    changed = True
                    if self.on_lockout:
                        self.on_lockout(reason)

        if changed:
            save_config(self.app_config)

        return RiskStatus(
            day_start_balance=round(day_start, 2),
            initial_account_balance=round(initial_bal, 2),
            current_equity=account.equity,
            current_balance=account.balance,
            daily_pnl=daily_pnl,
            daily_pnl_pct=daily_pnl_pct,
            daily_drawdown_pct=daily_dd_pct,
            daily_limit_pct=self.cfg.daily_drawdown_limit_pct,
            remaining_daily_buffer_usd=remaining_usd,
            remaining_daily_buffer_pct=remaining_pct,
            overall_drawdown_pct=overall_dd_pct,
            max_overall_drawdown_pct=self.cfg.max_overall_drawdown_pct,
            is_locked_out=self.cfg.is_locked_out,
            lockout_reason=self.cfg.lockout_reason,
            open_positions_count=len(positions),
            max_open_positions=self.cfg.max_open_positions,
            auto_close_on_daily_limit=self.cfg.auto_close_on_daily_limit,
            lockout_on_daily_limit=self.cfg.lockout_on_daily_limit,
        )

    def can_open_trade(self, positions_count: int) -> tuple[bool, str]:
        if self.cfg.is_locked_out:
            return False, f"Trading locked out: {self.cfg.lockout_reason or 'Daily drawdown limit reached'}"
        if positions_count >= self.cfg.max_open_positions:
            return False, f"Max open positions reached ({positions_count}/{self.cfg.max_open_positions})"
        return True, "OK"

    def update_config(self, new_risk: RiskConfig) -> RiskConfig:
        # Preserve runtime tracking fields unless explicitly supplied
        if new_risk.day_start_balance is None:
            new_risk.day_start_balance = self.cfg.day_start_balance
        if new_risk.initial_account_balance is None:
            new_risk.initial_account_balance = self.cfg.initial_account_balance
        if new_risk.last_rollover_date is None:
            new_risk.last_rollover_date = self.cfg.last_rollover_date
        self.app_config.risk = new_risk
        save_config(self.app_config)
        self.log(
            "info",
            "RiskGuard",
            f"Updated risk rules: Daily Limit {new_risk.daily_drawdown_limit_pct}%, Auto-Close={new_risk.auto_close_on_daily_limit}, Lockout={new_risk.lockout_on_daily_limit}",
        )
        return self.cfg

    def unlock(self) -> None:
        self.cfg.is_locked_out = False
        self.cfg.lockout_reason = None
        save_config(self.app_config)
        self.log("warning", "RiskGuard", "Trading lockout manually cleared by user.")

    def reset_day(self, current_balance: float) -> None:
        self.cfg.day_start_balance = round(current_balance, 2)
        self.cfg.last_rollover_date = self._current_trading_day()
        self.cfg.is_locked_out = False
        self.cfg.lockout_reason = None
        save_config(self.app_config)
        self.log("info", "RiskGuard", f"Day-start balance manually reset to ${self.cfg.day_start_balance:,.2f}.")
