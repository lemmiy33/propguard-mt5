from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field


class OrderSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class RiskConfig(BaseModel):
    daily_drawdown_limit_pct: float = Field(default=3.5, ge=0.1, le=50.0)
    max_overall_drawdown_pct: float = Field(default=8.0, ge=0.5, le=80.0)
    auto_close_on_daily_limit: bool = True
    lockout_on_daily_limit: bool = True
    max_risk_per_trade_pct: float = Field(default=0.5, ge=0.05, le=10.0)
    max_open_positions: int = Field(default=5, ge=1, le=50)
    day_start_balance: Optional[float] = None
    initial_account_balance: Optional[float] = None
    rollover_hour_utc: int = Field(default=0, ge=0, le=23)
    last_rollover_date: Optional[str] = None
    is_locked_out: bool = False
    lockout_reason: Optional[str] = None


class MT5Config(BaseModel):
    mode: Literal["auto", "mt5", "simulator"] = "auto"
    terminal_path: Optional[str] = None
    login: Optional[int] = None
    password: Optional[str] = None
    server: Optional[str] = None
    default_symbols: list[str] = Field(
        default_factory=lambda: ["XAUUSD", "EURUSD", "GBPUSD", "USDJPY", "US30", "NAS100"]
    )


class PropFirmRules(BaseModel):
    firm_name: str = "Omo 2-Step"
    account_size: float = 2000.0
    current_phase: Literal["Phase 1", "Phase 2", "Funded"] = "Phase 1"
    phase1_target_pct: float = 6.0
    phase2_target_pct: float = 8.0
    max_loss_pct: float = 8.0
    daily_loss_pct: float = 4.0
    guard_daily_limit_pct: float = 3.5
    profit_split_pct: float = 80.0
    payout_frequency: str = "10 business days"
    trading_guidelines: list[str] = Field(
        default_factory=lambda: [
            "Daily Loss Limit is $70 (3.5%) — hitting $80 (4%) is straight disqualification!",
            "Max Overall Loss is 8% ($160) — never let equity drop below $1,840.",
            "Phase 1 Profit Target is 6% ($120); Phase 2 Target is 8% ($160).",
            "Risk max 0.5% ($10) per trade and always attach a Stop Loss.",
            "Funded payouts every 10 business days with 80% profit split.",
        ]
    )


class AppConfig(BaseModel):
    risk: RiskConfig = Field(default_factory=RiskConfig)
    mt5: MT5Config = Field(default_factory=MT5Config)
    rules: PropFirmRules = Field(default_factory=PropFirmRules)


class AccountInfo(BaseModel):
    connected: bool
    mode: Literal["mt5", "simulator"]
    login: int
    server: str
    currency: str = "USD"
    balance: float
    equity: float
    margin: float
    free_margin: float
    margin_level: float = 0.0
    floating_pnl: float
    leverage: int = 100
    trade_allowed: bool = True
    error: Optional[str] = None


class TickInfo(BaseModel):
    symbol: str
    bid: float
    ask: float
    spread_points: float
    digits: int
    point: float
    time: int


class Candle(BaseModel):
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: int = 0


class PositionInfo(BaseModel):
    ticket: int
    symbol: str
    side: OrderSide
    volume: float
    open_price: float
    current_price: float
    sl: float
    tp: float
    sl_usd: float = 0.0
    tp_usd: float = 0.0
    profit: float
    swap: float = 0.0
    comment: str = ""
    open_time: int
    magic: int = 0


class PlaceOrderRequest(BaseModel):
    symbol: str
    side: OrderSide
    volume: float = Field(gt=0.0, le=100.0)
    sl: Optional[float] = 0.0
    tp: Optional[float] = 0.0
    comment: str = "Manual"
    magic: int = 0


class ModifyPositionRequest(BaseModel):
    sl: Optional[float] = None
    tp: Optional[float] = None


class RiskStatus(BaseModel):
    day_start_balance: float
    initial_account_balance: float
    current_equity: float
    current_balance: float
    daily_pnl: float
    daily_pnl_pct: float
    daily_drawdown_pct: float
    daily_limit_pct: float
    remaining_daily_buffer_usd: float
    remaining_daily_buffer_pct: float
    overall_drawdown_pct: float
    max_overall_drawdown_pct: float
    is_locked_out: bool
    lockout_reason: Optional[str] = None
    open_positions_count: int
    max_open_positions: int
    auto_close_on_daily_limit: bool
    lockout_on_daily_limit: bool


class StrategyConfig(BaseModel):
    id: str
    name: str
    strategy_type: Literal["ai_confluence", "ema_rsi", "breakout"] = "ai_confluence"
    symbol: str = "EURUSD"
    timeframe: Literal["M1", "M5", "M15", "H1"] = "M5"
    volume: float = Field(default=0.1, gt=0.0, le=50.0)
    sl_pips: float = Field(default=20.0, ge=1.0, le=5000.0)
    tp_pips: float = Field(default=40.0, ge=1.0, le=10000.0)
    fast_ema: int = Field(default=9, ge=2, le=100)
    slow_ema: int = Field(default=21, ge=3, le=200)
    rsi_period: int = Field(default=14, ge=2, le=50)
    enabled: bool = False


class StrategyRuntime(BaseModel):
    config: StrategyConfig
    status: Literal["stopped", "running", "paused_risk", "error"] = "stopped"
    last_signal: Optional[str] = None
    last_checked_at: Optional[str] = None
    trades_executed: int = 0
    last_error: Optional[str] = None


class LogEntry(BaseModel):
    id: str
    timestamp: str
    level: Literal["info", "success", "warning", "error"]
    source: str
    message: str


def now_iso() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
