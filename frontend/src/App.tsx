import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BookOpen,
  Bot,
  CheckCircle2,
  ExternalLink,
  Lock,
  Newspaper,
  Play,
  Plus,
  RefreshCw,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Square,
  Target,
  Trash2,
  Unlock,
  X,
} from "lucide-react";
import { CandleChart } from "./components/CandleChart";
import {
  AccountInfo,
  AIAnalysis,
  Candle,
  LogEntry,
  MT5Config,
  NewsItem,
  OrderSide,
  PositionInfo,
  PropFirmRules,
  RiskStatus,
  StrategyConfig,
  StrategyRuntime,
  TickInfo,
} from "./types";

const TIMEFRAMES: Array<"M1" | "M5" | "M15" | "H1" | "H4"> = ["M1", "M5", "M15", "H1", "H4"];

const TRADING_QUOTES = [
  "Protect your capital first; profits follow discipline. — Paul Tudor Jones",
  "The trend is your friend until the end when it bends. — Ed Seykota",
  "Plan your trade and trade your plan, never revenge trade. — Mark Douglas",
  "Cut losses short and let your winners run. — Jesse Livermore",
  "Risk comes from not knowing what you are doing. — Warren Buffett",
  "It is not whether you are right or wrong, but how much you make when right. — George Soros",
];

const LED_COLORS = [
  "#ff2e63",
  "#00ff9d",
  "#00f0ff",
  "#ffb020",
  "#d946ef",
  "#6b8cff",
];

function fmtMoney(v: number) {
  return v.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export default function App() {
  const [symbol, setSymbol] = useState("XAUUSD");
  const [timeframe, setTimeframe] = useState<"M1" | "M5" | "M15" | "H1" | "H4">("M5");
  const [symbols, setSymbols] = useState<string[]>([
    "XAUUSD",
    "EURUSD",
    "GBPUSD",
    "USDJPY",
    "US30",
    "NAS100",
  ]);

  const [account, setAccount] = useState<AccountInfo | null>(null);
  const [positions, setPositions] = useState<PositionInfo[]>([]);
  const [risk, setRisk] = useState<RiskStatus | null>(null);
  const [tick, setTick] = useState<TickInfo | null>(null);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [strategies, setStrategies] = useState<StrategyRuntime[]>([]);
  const [rules, setRules] = useState<PropFirmRules | null>(null);
  const [logs, setLogs] = useState<LogEntry[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [wsConnected, setWsConnected] = useState(false);

  // AI Market Analyst state
  const [aiAnalysis, setAiAnalysis] = useState<AIAnalysis | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiChatInput, setAiChatInput] = useState("");
  const [aiChatMessages, setAiChatMessages] = useState<Array<{ role: "user" | "ai"; text: string }>>([
    {
      role: "ai",
      text: "Ask me to manage trades! Try: 'set tp to all my positions to 3799.92' or 'move sl to breakeven'.",
    },
  ]);

  // Order ticket state
  const [volume, setVolume] = useState("0.02");
  const [slPips, setSlPips] = useState("20");
  const [tpPips, setTpPips] = useState("40");
  const [riskPctCalc, setRiskPctCalc] = useState("0.5");
  const [orderMsg, setOrderMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Risk config form
  const [dailyLimitInput, setDailyLimitInput] = useState("3.5");
  const [maxOverallInput, setMaxOverallInput] = useState("8.0");
  const [maxPosInput, setMaxPosInput] = useState("5");
  const [autoCloseInput, setAutoCloseInput] = useState(true);
  const [lockoutInput, setLockoutInput] = useState(true);
  const riskSyncedRef = useRef(false);

  // Modals — Rules popup opens automatically on launch so user always remembers!
  const [showRulesModal, setShowRulesModal] = useState(true);
  const [viewMode, setViewMode] = useState<"mt5" | "chart">("mt5");
  const [showAiOverlays, setShowAiOverlays] = useState(true);
  const [pendingConfirm, setPendingConfirm] = useState<{
    title: string;
    summary: string;
    questions: string[];
    severity: "amber" | "red" | "green";
    confirmLabel: string;
    onConfirm: () => Promise<void> | void;
  } | null>(null);
  const [showMt5Modal, setShowMt5Modal] = useState(false);
  const [mt5Cfg, setMt5Cfg] = useState<MT5Config>({
    mode: "auto",
    terminal_path: "",
    login: null,
    password: "",
    server: "",
    default_symbols: ["EURUSD", "XAUUSD", "GBPUSD", "USDJPY", "US30", "NAS100"],
  });

  const [showNewStratModal, setShowNewStratModal] = useState(false);
  const [newStrat, setNewStrat] = useState<StrategyConfig>({
    id: "",
    name: "XAUUSD AI Confluence",
    strategy_type: "ai_confluence",
    symbol: "XAUUSD",
    timeframe: "M5",
    volume: 0.01,
    sl_pips: 30,
    tp_pips: 60,
    fast_ema: 9,
    slow_ema: 21,
    rsi_period: 14,
    enabled: false,
  });

  const wsRef = useRef<WebSocket | null>(null);

  // Initial state fetch
  useEffect(() => {
    fetch(`/api/state?symbol=${symbol}&timeframe=${timeframe}`)
      .then((r) => r.json())
      .then((data) => {
        if (data.account) setAccount(data.account);
        if (data.positions) setPositions(data.positions);
        if (data.risk) setRisk(data.risk);
        if (data.tick) setTick(data.tick);
        if (data.candles) setCandles(data.candles);
        if (data.strategies) setStrategies(data.strategies);
        if (data.symbols) setSymbols(data.symbols);
        if (data.rules) setRules(data.rules);
        if (data.logs) setLogs(data.logs);
        if (data.mt5_config) setMt5Cfg((prev) => ({ ...prev, ...data.mt5_config }));
      })
      .catch(() => {});

    fetchNews();
    const newsTimer = window.setInterval(fetchNews, 90000);
    return () => clearInterval(newsTimer);
  }, []);

  async function fetchNews() {
    try {
      const res = await fetch("/api/news?limit=12");
      if (res.ok) {
        const data = await res.json();
        if (data.items) setNews(data.items);
      }
    } catch {
      // ignore
    }
  }

  // Sync risk inputs once on load
  useEffect(() => {
    if (risk && !riskSyncedRef.current) {
      riskSyncedRef.current = true;
      setDailyLimitInput(String(risk.daily_limit_pct));
      setMaxOverallInput(String(risk.max_overall_drawdown_pct));
      setMaxPosInput(String(risk.max_open_positions));
      setAutoCloseInput(risk.auto_close_on_daily_limit);
      setLockoutInput(risk.lockout_on_daily_limit);
    }
  }, [risk]);

  // Live WebSocket stream
  useEffect(() => {
    let closedByUs = false;
    let reconnectTimer: number | undefined;

    function connect() {
      const proto = window.location.protocol === "https:" ? "wss" : "ws";
      const ws = new WebSocket(
        `${proto}://${window.location.host}/ws?symbol=${symbol}&timeframe=${timeframe}`
      );
      wsRef.current = ws;

      ws.onopen = () => setWsConnected(true);
      ws.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.account) setAccount(data.account);
          if (data.positions) setPositions(data.positions);
          if (data.risk) setRisk(data.risk);
          if (data.tick) setTick(data.tick);
          if (data.candles) setCandles(data.candles);
          if (data.strategies) setStrategies(data.strategies);
          if (data.rules) setRules(data.rules);
          if (data.logs) setLogs(data.logs);
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        setWsConnected(false);
        if (!closedByUs) {
          reconnectTimer = window.setTimeout(connect, 1500);
        }
      };
    }

    connect();
    return () => {
      closedByUs = true;
      if (reconnectTimer) clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  // Notify WS + refresh AI analysis when symbol/timeframe changes
  useEffect(() => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ symbol, timeframe }));
    }
    runAiAnalysis();
  }, [symbol, timeframe]);

  async function runAiAnalysis() {
    setAiLoading(true);
    try {
      const res = await fetch(`/api/ai/analysis?symbol=${symbol}&timeframe=${timeframe}`);
      if (res.ok) {
        setAiAnalysis(await res.json());
      }
    } catch {
      // ignore
    } finally {
      setAiLoading(false);
    }
  }

  async function submitAiCommand(customPrompt?: string) {
    const text = (customPrompt ?? aiChatInput).trim();
    if (!text) return;
    if (!customPrompt) setAiChatInput("");
    setAiChatMessages((prev) => [...prev.slice(-6), { role: "user", text }]);

    try {
      const res = await fetch("/api/ai/command", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ prompt: text, dry_run: true }),
      });
      const data = await res.json();
      if (!data.ok || !data.requires_confirm) {
        setAiChatMessages((prev) => [...prev.slice(-6), { role: "ai", text: data.reply }]);
        return;
      }

      setPendingConfirm({
        title: "AI Command — Confirm MT5 Action",
        summary: data.summary || text,
        questions: [
          ...(data.actions || []).slice(0, 4),
          `Confirm executing this AI command on your live MT5 positions?`,
        ],
        severity: "amber",
        confirmLabel: "Execute AI Command",
        onConfirm: async () => {
          const execRes = await fetch("/api/ai/command", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ prompt: text, dry_run: false }),
          });
          const execData = await execRes.json();
          setAiChatMessages((prev) => [...prev.slice(-6), { role: "ai", text: execData.reply }]);
        },
      });
    } catch (e) {
      setAiChatMessages((prev) => [...prev.slice(-6), { role: "ai", text: `Error: ${e}` }]);
    }
  }

  function applyAiSetup() {
    if (!aiAnalysis?.setup) return;
    const setup = aiAnalysis.setup;
    setPendingConfirm({
      title: "AI Helper — Apply Setup to Ticket?",
      summary: `Apply ${setup.side} ${setup.safe_lot} lot (SL ${setup.sl_pips}p / TP ${setup.tp_pips}p, R:R ${setup.rr}) to your Order Ticket.`,
      questions: [
        `Does ${setup.safe_lot} lot match your 0.25%–0.50% prop-firm risk budget?`,
        `Have you checked Myfxbook Live News for upcoming high-impact events?`,
      ],
      severity: "amber",
      confirmLabel: "Apply to Ticket",
      onConfirm: () => {
        setVolume(String(setup.safe_lot));
        setSlPips(String(setup.sl_pips));
        setTpPips(String(setup.tp_pips));
        setOrderMsg(
          `AI ${setup.side} setup applied (${setup.safe_lot} lot, SL ${setup.sl_pips}p / TP ${setup.tp_pips}p)`
        );
      },
    });
  }

  const ddRatio = useMemo(() => {
    if (!risk || risk.daily_limit_pct <= 0) return 0;
    return Math.min(100, (risk.daily_drawdown_pct / risk.daily_limit_pct) * 100);
  }, [risk]);

  const positionsTotals = useMemo(() => {
    let totalTp = 0;
    let totalSl = 0;
    let missingSl = 0;
    for (const p of positions) {
      totalTp += p.tp_usd ?? 0;
      totalSl += p.sl_usd ?? 0;
      if (!p.sl || p.sl <= 0) missingSl += 1;
    }
    return { totalTp, totalSl, missingSl };
  }, [positions]);

  const challengeStats = useMemo(() => {
    const base = rules?.account_size ?? 2000;
    const eq = account?.equity ?? base;
    const phase = rules?.current_phase ?? "Phase 1";
    const targetPct =
      phase === "Phase 1"
        ? rules?.phase1_target_pct ?? 6
        : phase === "Phase 2"
        ? rules?.phase2_target_pct ?? 8
        : 0;
    const targetUsd = base * (targetPct / 100);
    const pnl = eq - base;
    const pctDone = targetUsd > 0 ? Math.max(0, Math.min(100, (pnl / targetUsd) * 100)) : 100;
    const maxLossFloor = base * (1 - (rules?.max_loss_pct ?? 8) / 100);
    const dayStart = risk?.day_start_balance ?? base;
    const guardDailyFloor = dayStart - 70;
    const guardDailyLeft = Math.max(0, eq - guardDailyFloor);
    const hardDailyFloor = dayStart - 80;
    const hardDailyLeft = Math.max(0, eq - hardDailyFloor);
    const overallLeft = Math.max(0, eq - maxLossFloor);
    const toTarget = Math.max(0, base + targetUsd - eq);
    const safeRiskLow = eq * 0.0025;
    const safeRiskHigh = eq * 0.005;
    return {
      base,
      eq,
      phase,
      targetPct,
      targetUsd,
      pnl,
      pctDone,
      maxLossFloor,
      guardDailyFloor,
      guardDailyLeft,
      hardDailyFloor,
      hardDailyLeft,
      overallLeft,
      toTarget,
      safeRiskLow,
      safeRiskHigh,
    };
  }, [rules, account, risk]);

  function requestPlaceOrder(side: OrderSide) {
    const slP = parseFloat(slPips) || 0;
    const tpP = parseFloat(tpPips) || 0;
    const vol = parseFloat(volume) || 0.01;
    const questions = [
      slP > 0
        ? `Stop Loss is set to ${slP} pips — are you comfortable with the max dollar loss if hit?`
        : "WARNING: Stop Loss is 0! Prop-firm rules require a Stop Loss on every trade.",
      `Today's remaining buffer: $${fmtMoney(challengeStats.guardDailyLeft)} before -$70 limit ($${fmtMoney(challengeStats.hardDailyLeft)} before -$80 disqualification). Still proceed?`,
      aiAnalysis
        ? `AI Analyst says ${aiAnalysis.bias} (${aiAnalysis.confidence}% confidence) on ${symbol} ${timeframe}. Does this align with your plan?`
        : `Have you verified trend & Myfxbook news before entering ${symbol}?`,
    ];
    setPendingConfirm({
      title: `AI Helper — Confirm ${side} ${vol} ${symbol}?`,
      summary: `Market ${side} · ${vol} lot · SL ${slP}p / TP ${tpP}p`,
      questions,
      severity: slP <= 0 || challengeStats.hardDailyLeft < 20 ? "red" : side === "BUY" ? "green" : "amber",
      confirmLabel: `Execute ${side} Order`,
      onConfirm: () => placeOrder(side),
    });
  }

  async function placeOrder(side: OrderSide) {
    if (!tick) return;
    setBusy(true);
    setOrderMsg(null);
    try {
      const pipSize = tick.point * (tick.digits === 3 || tick.digits === 5 ? 10 : 1);
      const entry = side === "BUY" ? tick.ask : tick.bid;
      const slP = parseFloat(slPips) || 0;
      const tpP = parseFloat(tpPips) || 0;
      const sl =
        slP > 0
          ? Number((side === "BUY" ? entry - slP * pipSize : entry + slP * pipSize).toFixed(tick.digits))
          : 0;
      const tp =
        tpP > 0
          ? Number((side === "BUY" ? entry + tpP * pipSize : entry - tpP * pipSize).toFixed(tick.digits))
          : 0;

      const res = await fetch("/api/orders", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol,
          side,
          volume: parseFloat(volume) || 0.01,
          sl,
          tp,
          comment: "Manual Terminal",
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setOrderMsg(data.detail || "Order rejected");
      } else {
        setOrderMsg(data.message);
      }
    } catch (e) {
      setOrderMsg(`Network error: ${e}`);
    } finally {
      setBusy(false);
    }
  }

  async function calcLotByRisk() {
    try {
      const res = await fetch("/api/orders/calc-lot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          symbol,
          risk_pct: parseFloat(riskPctCalc) || 0.5,
          sl_pips: parseFloat(slPips) || 20,
        }),
      });
      const data = await res.json();
      if (data.lot) {
        setVolume(String(data.lot));
        setOrderMsg(`Sized ${data.lot} lots (~$${data.risk_usd} risk)`);
      }
    } catch {
      // ignore
    }
  }

  function closePosition(ticket: number) {
    const pos = positions.find((p) => p.ticket === ticket);
    setPendingConfirm({
      title: `AI Helper — Close Position #${ticket}?`,
      summary: pos
        ? `${pos.side} ${pos.volume} ${pos.symbol} · Current P&L: ${pos.profit >= 0 ? "+" : ""}$${fmtMoney(pos.profit)}`
        : `Close ticket #${ticket}`,
      questions: [
        "Are you closing according to your plan (not out of panic or impatience)?",
      ],
      severity: "amber",
      confirmLabel: "Close Position",
      onConfirm: async () => {
        await fetch(`/api/positions/${ticket}/close`, { method: "POST" });
      },
    });
  }

  function flattenAll() {
    setPendingConfirm({
      title: "AI Helper — Flatten ALL Open Positions?",
      summary: `Closes all ${positions.length} open position(s) immediately at market price.`,
      questions: [
        "Confirm emergency / full-exit flatten of all active trades?",
      ],
      severity: "red",
      confirmLabel: "Flatten All Now",
      onConfirm: async () => {
        await fetch("/api/positions/close-all", { method: "POST" });
      },
    });
  }

  function saveRiskRules() {
    const newLimit = parseFloat(dailyLimitInput) || 3.5;
    setPendingConfirm({
      title: "AI Helper — Save Prop-Firm Risk Rules?",
      summary: `Daily Guard: ${newLimit}% · Max Overall: ${maxOverallInput}% · Max Positions: ${maxPosInput}`,
      questions: [
        newLimit > 3.5
          ? `WARNING: ${newLimit}% is above 3.5% ($70). Omo disqualifies at 4% ($80) — keep a safety buffer?`
          : "Confirm updating your PropGuard automatic protection rules?",
      ],
      severity: newLimit > 3.5 ? "red" : "amber",
      confirmLabel: "Save Risk Rules",
      onConfirm: async () => {
        await fetch("/api/risk/config", {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            daily_drawdown_limit_pct: newLimit,
            max_overall_drawdown_pct: parseFloat(maxOverallInput) || 8.0,
            max_open_positions: parseInt(maxPosInput, 10) || 5,
            auto_close_on_daily_limit: autoCloseInput,
            lockout_on_daily_limit: lockoutInput,
            is_locked_out: risk?.is_locked_out ?? false,
            lockout_reason: risk?.lockout_reason ?? null,
          }),
        });
      },
    });
  }

  async function updatePhase(phase: PropFirmRules["current_phase"]) {
    if (!rules) return;
    const updated = { ...rules, current_phase: phase };
    setRules(updated);
    await fetch("/api/rules", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updated),
    });
  }

  function unlockTrading() {
    setPendingConfirm({
      title: "AI Helper — Unlock Daily Lockout?",
      summary: "PropGuard locked trading to protect your Omo 2-Step account from -$80 disqualification.",
      questions: [
        `You have $${fmtMoney(challengeStats.hardDailyLeft)} left before -$80 disqualification. Are you sure you want to override the lock?`,
      ],
      severity: "red",
      confirmLabel: "Yes, Unlock Trading",
      onConfirm: async () => {
        await fetch("/api/risk/unlock", { method: "POST" });
      },
    });
  }

  function resetDayBalance() {
    setPendingConfirm({
      title: "AI Helper — Reset Day-Start Balance?",
      summary: `Sets Day-Start Balance to current MT5 balance ($${fmtMoney(account?.balance ?? 0)}).`,
      questions: [
        "Only reset if a new broker trading day has started — resetting mid-day hides today's drawdown!",
      ],
      severity: "red",
      confirmLabel: "Reset Day Balance",
      onConfirm: async () => {
        await fetch("/api/risk/reset-day", { method: "POST" });
      },
    });
  }

  async function simulateLoss() {
    await fetch("/api/simulator/adjust-balance", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ delta_usd: -5000 }),
    });
  }

  function toggleStrategy(id: string, enabled: boolean) {
    const rt = strategies.find((s) => s.config.id === id);
    if (!enabled) {
      fetch(`/api/strategies/${id}/toggle?enabled=false`, { method: "POST" });
      return;
    }
    setPendingConfirm({
      title: `AI Helper — Start Automated Bot?`,
      summary: rt
        ? `${rt.config.name} · ${rt.config.symbol} ${rt.config.timeframe} · ${rt.config.volume} lot (SL ${rt.config.sl_pips}p / TP ${rt.config.tp_pips}p)`
        : "Start automated trading strategy",
      questions: [
        "Is MT5 Algo Trading enabled (green) in your MetaTrader 5 terminal?",
        `Remaining daily buffer is $${fmtMoney(challengeStats.hardDailyLeft)} before -$80 disqualification. Ready for auto-execution?`,
      ],
      severity: challengeStats.hardDailyLeft < 20 ? "red" : "amber",
      confirmLabel: "Start Automated Bot",
      onConfirm: async () => {
        await fetch(`/api/strategies/${id}/toggle?enabled=true`, { method: "POST" });
      },
    });
  }

  async function deleteStrategy(id: string) {
    await fetch(`/api/strategies/${id}`, { method: "DELETE" });
  }

  async function createStrategy() {
    const id = `strat-${Date.now().toString(36)}`;
    await fetch("/api/strategies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...newStrat, id }),
    });
    setShowNewStratModal(false);
  }

  async function createAiBotForSymbol() {
    const id = `strat-ai-${Date.now().toString(36)}`;
    const sl = aiAnalysis?.setup?.sl_pips ?? 25;
    const tp = aiAnalysis?.setup?.tp_pips ?? 50;
    const lot = aiAnalysis?.setup?.safe_lot ?? 0.01;
    await fetch("/api/strategies", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        id,
        name: `${symbol} AI Confluence (${timeframe})`,
        strategy_type: "ai_confluence",
        symbol,
        timeframe: timeframe === "H4" ? "H1" : timeframe,
        volume: lot,
        sl_pips: sl,
        tp_pips: tp,
        fast_ema: 9,
        slow_ema: 21,
        rsi_period: 14,
        enabled: false,
      }),
    });
  }

  async function saveMt5Connection() {
    const res = await fetch("/api/mt5/connect", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(mt5Cfg),
    });
    const data = await res.json();
    if (!res.ok) {
      alert(data.detail || "MT5 connection failed");
      return;
    }
    setShowMt5Modal(false);
  }

  async function focusMt5Window() {
    await fetch("/api/mt5/focus-window", { method: "POST" });
  }

  return (
    <div className="app-shell">
      {/* Top Bar */}
      <header className="topbar">
        <div className="brand">
          <div className="brand-logo">
            <ShieldCheck size={18} color="#10b981" />
          </div>
          <div>
            <div className="brand-title">PropGuard MT5</div>
          </div>
          {account?.mode === "mt5" ? (
            <span className="badge badge-green">MT5 LIVE · {account.login}</span>
          ) : (
            <span className="badge badge-amber">SIMULATOR MODE</span>
          )}
          <span className={`badge ${wsConnected ? "badge-blue" : "badge-red"}`}>
            {wsConnected ? "STREAMING" : "OFFLINE"}
          </span>
        </div>

        <div className="metrics-strip">
          <div className="metric-item">
            <span className="metric-label">Balance</span>
            <span className="metric-value mono">${fmtMoney(account?.balance ?? 0)}</span>
          </div>
          <div className="metric-item">
            <span className="metric-label">Equity</span>
            <span className="metric-value mono">${fmtMoney(account?.equity ?? 0)}</span>
          </div>
          <div className="metric-item">
            <span className="metric-label">Free Margin</span>
            <span className="metric-value mono">${fmtMoney(account?.free_margin ?? 0)}</span>
          </div>
          <div className="metric-item">
            <span className="metric-label">Floating P&amp;L</span>
            <span
              className={`metric-value mono ${
                (account?.floating_pnl ?? 0) >= 0 ? "text-green" : "text-red"
              }`}
            >
              {(account?.floating_pnl ?? 0) >= 0 ? "+" : ""}$
              {fmtMoney(account?.floating_pnl ?? 0)}
            </span>
          </div>
          <div className="metric-item">
            <span className="metric-label">Daily P&amp;L</span>
            <span
              className={`metric-value mono ${
                (risk?.daily_pnl ?? 0) >= 0 ? "text-green" : "text-red"
              }`}
            >
              {(risk?.daily_pnl ?? 0) >= 0 ? "+" : ""}${fmtMoney(risk?.daily_pnl ?? 0)} (
              {(risk?.daily_pnl_pct ?? 0).toFixed(2)}%)
            </span>
          </div>

          <button className="btn-ghost btn-sm" onClick={() => setShowRulesModal(true)}>
            <BookOpen size={14} color="#ffb800" /> Rules
          </button>
          <button className="btn-ghost btn-sm" onClick={() => setShowMt5Modal(true)}>
            <Settings size={14} /> MT5 Setup
          </button>

          {/* Long Rectangle Multi-Colour LED Trading Quotes Scroller on Top-Right */}
          <div className="led-scroller-box" title="Hover to pause LED trading quotes">
            <div className="led-scroller-track">
              {TRADING_QUOTES.join("   ★   ")
                .split(" ")
                .map((word, idx) => {
                  const color = LED_COLORS[idx % LED_COLORS.length];
                  return (
                    <span
                      key={idx}
                      style={{
                        color,
                        textShadow: `0 0 8px ${color}`,
                      }}
                    >
                      {word}
                    </span>
                  );
                })}
            </div>
          </div>
        </div>
      </header>

      {/* Omo 2-Step Challenge Progress Strip */}
      <div className="challenge-bar">
        <div className="row" style={{ gap: 10 }}>
          <span className="badge badge-purple">
            <Target size={12} /> {rules?.firm_name ?? "Omo 2-Step"} · ${fmtMoney(challengeStats.base)} ·{" "}
            {challengeStats.phase}
          </span>
          {challengeStats.targetPct > 0 && (
            <div className="row" style={{ gap: 8 }}>
              <span className="text-muted">
                Target ({challengeStats.targetPct}% / ${fmtMoney(challengeStats.targetUsd)}):
              </span>
              <div className="progress-track" style={{ width: 140 }}>
                <div
                  className="progress-fill"
                  style={{ width: `${challengeStats.pctDone}%`, background: "var(--blue)" }}
                />
              </div>
              <span className="mono">
                {challengeStats.pnl >= 0 ? "+" : ""}${fmtMoney(challengeStats.pnl)} (
                {challengeStats.pctDone.toFixed(0)}%)
              </span>
            </div>
          )}
        </div>

        <div className="top-right-scroll-bar mono">
          <span className="reminder-pill">
            <span className="text-muted">Limit (-$70):</span>
            <strong className={challengeStats.guardDailyLeft < 10 ? "text-amber" : "text-green"}>
              ${fmtMoney(challengeStats.guardDailyFloor)} (+${fmtMoney(challengeStats.guardDailyLeft)})
            </strong>
          </span>
          <span className="reminder-pill">
            <span className="text-muted">Disq (-$80):</span>
            <strong className="text-red">
              ${fmtMoney(challengeStats.hardDailyFloor)} (+${fmtMoney(challengeStats.hardDailyLeft)})
            </strong>
          </span>
          <span className="reminder-pill">
            <span className="text-muted">Max Floor (8%):</span>
            <strong className="text-red">
              ${fmtMoney(challengeStats.maxLossFloor)} (+${fmtMoney(challengeStats.overallLeft)})
            </strong>
          </span>
          <span className="reminder-pill">
            <span className="text-muted">Safe Risk:</span>
            <strong style={{ color: "var(--blue)" }}>
              ${fmtMoney(challengeStats.safeRiskLow)}–${fmtMoney(challengeStats.safeRiskHigh)}
            </strong>
          </span>
          <span className="reminder-pill">
            <span className="text-muted">Split:</span>
            <strong className="text-green">{rules?.profit_split_pct ?? 80}%</strong>
          </span>
        </div>
      </div>

      {/* Prop-Firm Lockout Banner */}
      {risk?.is_locked_out && (
        <div className="lockout-banner">
          <div className="row">
            <Lock size={18} />
            <div>
              <strong>TRADING LOCKED OUT:</strong> {risk.lockout_reason}
            </div>
          </div>
          <div className="row">
            <button className="btn-ghost btn-sm" onClick={unlockTrading}>
              <Unlock size={13} /> Unlock Trading
            </button>
            <button className="btn-ghost btn-sm" onClick={resetDayBalance}>
              <RefreshCw size={13} /> Reset Day Balance
            </button>
          </div>
        </div>
      )}

      {/* Main Workspace */}
      <main className="workspace-grid">
        {/* Left Column: Chart + Ticket + Positions + Logs */}
        <div className="left-column">
          <div className="chart-ticket-row">
            {/* Live MT5 Terminal Mirror / Chart Panel */}
            <section className="panel">
              <div className="panel-header" style={{ flexWrap: "wrap" }}>
                <div className="row" style={{ flexWrap: "wrap" }}>
                  <div className="pill-tabs">
                    <button
                      className={`pill-tab ${viewMode === "mt5" ? "active" : ""}`}
                      onClick={() => setViewMode("mt5")}
                    >
                      MT5 Live Terminal
                    </button>
                    <button
                      className={`pill-tab ${viewMode === "chart" ? "active" : ""}`}
                      onClick={() => setViewMode("chart")}
                    >
                      Price Chart
                    </button>
                  </div>

                  <div className="pill-tabs">
                    {symbols.map((s) => (
                      <button
                        key={s}
                        className={`pill-tab ${symbol === s ? "active" : ""}`}
                        onClick={() => setSymbol(s)}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                  {viewMode === "chart" && (
                    <>
                      <div className="pill-tabs">
                        {TIMEFRAMES.map((tf) => (
                          <button
                            key={tf}
                            className={`pill-tab ${timeframe === tf ? "active" : ""}`}
                            onClick={() => setTimeframe(tf)}
                          >
                            {tf}
                          </button>
                        ))}
                      </div>
                      <button
                        className={`btn-sm ${showAiOverlays ? "btn-ai" : "btn-ghost"}`}
                        onClick={() => setShowAiOverlays((v) => !v)}
                        title="Toggle AI Support/Resistance, Trendline & H4 1-Week Forecast"
                      >
                        <Sparkles size={12} /> AI Draw {showAiOverlays ? "ON" : "OFF"}
                      </button>
                      {timeframe !== "H4" && (
                        <button
                          className="btn-ghost btn-sm"
                          onClick={() => {
                            setTimeframe("H4");
                            setShowAiOverlays(true);
                          }}
                        >
                          H4 1W Forecast
                        </button>
                      )}
                    </>
                  )}
                </div>

                <div className="row" style={{ gap: 8 }}>
                  {tick && (
                    <div className="row mono" style={{ fontSize: 12 }}>
                      <span className="text-red">BID {tick.bid.toFixed(tick.digits)}</span>
                      <span className="text-muted">·</span>
                      <span className="text-green">ASK {tick.ask.toFixed(tick.digits)}</span>
                      <span className="badge badge-blue">{tick.spread_points} pts</span>
                    </div>
                  )}
                  {viewMode === "mt5" && (
                    <button className="btn-primary btn-sm" onClick={focusMt5Window}>
                      Open / Focus MT5
                    </button>
                  )}
                </div>
              </div>
              <div className="panel-body">
                {viewMode === "mt5" ? (
                  <div
                    style={{
                      width: "100%",
                      minHeight: "340px",
                      background: "#090e17",
                      borderRadius: "6px",
                      overflow: "hidden",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <img
                      src="/api/mt5/window-stream"
                      alt="MT5 Live Terminal Stream"
                      style={{
                        width: "100%",
                        maxHeight: "420px",
                        objectFit: "contain",
                        display: "block",
                      }}
                    />
                  </div>
                ) : (
                  <CandleChart
                    candles={candles}
                    digits={tick?.digits ?? 5}
                    overlays={aiAnalysis?.overlays ?? null}
                    showAiOverlays={showAiOverlays}
                    positions={positions.filter((p) => p.symbol === symbol)}
                  />
                )}
              </div>
            </section>

            {/* Manual Order Ticket */}
            <section className="panel">
              <div className="panel-header">
                <span className="panel-title">
                  <Activity size={15} /> Order Ticket · {symbol}
                </span>
              </div>
              <div className="panel-body">
                <div className="field">
                  <label>Lot Size</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    value={volume}
                    onChange={(e) => setVolume(e.target.value)}
                  />
                </div>

                <div className="row" style={{ marginBottom: 10 }}>
                  <div className="field" style={{ flex: 1, marginBottom: 0 }}>
                    <label>SL (Pips)</label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      value={slPips}
                      onChange={(e) => setSlPips(e.target.value)}
                    />
                  </div>
                  <div className="field" style={{ flex: 1, marginBottom: 0 }}>
                    <label>TP (Pips)</label>
                    <input
                      type="number"
                      step="1"
                      min="0"
                      value={tpPips}
                      onChange={(e) => setTpPips(e.target.value)}
                    />
                  </div>
                </div>

                <div className="row" style={{ marginBottom: 12 }}>
                  <div className="field" style={{ width: 90, marginBottom: 0 }}>
                    <label>Risk %</label>
                    <input
                      type="number"
                      step="0.1"
                      min="0.1"
                      value={riskPctCalc}
                      onChange={(e) => setRiskPctCalc(e.target.value)}
                    />
                  </div>
                  <button
                    className="btn-ghost"
                    style={{ flex: 1, marginTop: 16 }}
                    onClick={calcLotByRisk}
                  >
                    Auto-Size Lot
                  </button>
                </div>

                <div className="row" style={{ gap: 8 }}>
                  <button
                    className="btn-buy"
                    disabled={busy || risk?.is_locked_out}
                    onClick={() => requestPlaceOrder("BUY")}
                  >
                    BUY MARKET
                  </button>
                  <button
                    className="btn-sell"
                    disabled={busy || risk?.is_locked_out}
                    onClick={() => requestPlaceOrder("SELL")}
                  >
                    SELL MARKET
                  </button>
                </div>

                {orderMsg && (
                  <div
                    className="mono"
                    style={{
                      marginTop: 10,
                      padding: "6px 8px",
                      borderRadius: 6,
                      background: "var(--bg-input)",
                      border: "1px solid var(--border)",
                      fontSize: 11,
                    }}
                  >
                    {orderMsg}
                  </div>
                )}
              </div>
            </section>
          </div>

          {/* Open Positions */}
          <section className="panel">
            <div className="panel-header" style={{ flexWrap: "wrap" }}>
              <span className="panel-title">
                Open Positions ({positions.length}/{risk?.max_open_positions ?? 5})
              </span>
              <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
                {positions.length > 0 && (
                  <>
                    <span className="badge badge-green mono">
                      Total TP: {positionsTotals.totalTp >= 0 ? "+" : ""}${fmtMoney(positionsTotals.totalTp)}
                    </span>
                    <span className="badge badge-red mono">
                      Total SL: {positionsTotals.totalSl >= 0 ? "+" : ""}${fmtMoney(positionsTotals.totalSl)}
                      {positionsTotals.missingSl > 0 ? ` (${positionsTotals.missingSl} no SL)` : ""}
                    </span>
                  </>
                )}
                <button
                  className="btn-danger btn-sm"
                  disabled={positions.length === 0}
                  onClick={flattenAll}
                >
                  <AlertTriangle size={13} /> Flatten All
                </button>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Ticket</th>
                    <th>Symbol</th>
                    <th>Side</th>
                    <th>Lot</th>
                    <th>Open</th>
                    <th>Current</th>
                    <th>SL</th>
                    <th>TP</th>
                    <th>Profit</th>
                    <th>Comment</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody className="mono">
                  {positions.length === 0 ? (
                    <tr>
                      <td colSpan={11} style={{ textAlign: "center", color: "var(--text-muted)", padding: 18 }}>
                        No open positions
                      </td>
                    </tr>
                  ) : (
                    positions.map((p) => (
                      <tr key={p.ticket}>
                        <td>#{p.ticket}</td>
                        <td>
                          <strong>{p.symbol}</strong>
                        </td>
                        <td className={p.side === "BUY" ? "text-green" : "text-red"}>{p.side}</td>
                        <td>{p.volume.toFixed(2)}</td>
                        <td>{p.open_price}</td>
                        <td>{p.current_price}</td>
                        <td>{p.sl || "-"}</td>
                        <td>{p.tp || "-"}</td>
                        <td className={p.profit >= 0 ? "text-green" : "text-red"}>
                          {p.profit >= 0 ? "+" : ""}${fmtMoney(p.profit)}
                        </td>
                        <td className="text-muted">{p.comment}</td>
                        <td>
                          <button
                            className="btn-ghost btn-sm"
                            onClick={() => closePosition(p.ticket)}
                          >
                            Close
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>

          {/* Live Myfxbook News + Execution Log */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
              gap: 12,
            }}
          >
            <section className="panel">
              <div className="panel-header">
                <span className="panel-title">
                  <Newspaper size={15} color="#00f0ff" /> Live News (Myfxbook)
                </span>
                <button className="btn-ghost btn-sm" onClick={fetchNews}>
                  <RefreshCw size={12} /> Refresh
                </button>
              </div>
              <div className="panel-body">
                <div className="log-list">
                  {news.length === 0 ? (
                    <div className="text-muted">Loading Myfxbook forex news...</div>
                  ) : (
                    news.map((n, idx) => (
                      <a
                        key={idx}
                        href={n.link}
                        target="_blank"
                        rel="noreferrer"
                        className="news-item"
                      >
                        <div className="row between" style={{ gap: 6 }}>
                          <strong style={{ fontSize: 12, lineHeight: 1.35 }}>{n.title}</strong>
                          <ExternalLink size={12} color="#00f0ff" style={{ flexShrink: 0 }} />
                        </div>
                        <span className="mono text-muted" style={{ fontSize: 10 }}>
                          {n.pub_date}
                        </span>
                      </a>
                    ))
                  )}
                </div>
              </div>
            </section>

            <section className="panel">
              <div className="panel-header">
                <span className="panel-title">Execution &amp; Risk Log</span>
              </div>
              <div className="panel-body">
                <div className="log-list mono">
                  {logs.map((l) => (
                    <div key={l.id} className="log-item">
                      <span className="text-muted">{l.timestamp.slice(11, 19)}</span>
                      <span
                        className={
                          l.level === "error"
                            ? "text-red"
                            : l.level === "warning"
                            ? "text-amber"
                            : l.level === "success"
                            ? "text-green"
                            : "text-muted"
                        }
                        style={{ minWidth: 85 }}
                      >
                        [{l.source}]
                      </span>
                      <span>{l.message}</span>
                    </div>
                  ))}
                </div>
              </div>
            </section>
          </div>
        </div>

        {/* Right Column: AI Analyst + Prop-Firm Risk Guard + Automated Strategies */}
        <div className="right-column">
          {/* AI Market & Risk Analyst */}
          <section className="panel panel-ai">
            <div className="panel-header">
              <span className="panel-title">
                <Sparkles size={15} color="#c084fc" /> AI Market &amp; Risk Analyst
              </span>
              <button className="btn-ai btn-sm" onClick={runAiAnalysis} disabled={aiLoading}>
                <RefreshCw size={12} /> {aiLoading ? "Analyzing..." : "Analyze"}
              </button>
            </div>
            <div className="panel-body">
              {!aiAnalysis ? (
                <div className="text-muted">Running live technical &amp; risk scan...</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 9 }}>
                  <div className="row between">
                    <span
                      className={`badge ${
                        aiAnalysis.bias === "BULLISH"
                          ? "badge-green"
                          : aiAnalysis.bias === "BEARISH"
                          ? "badge-red"
                          : "badge-blue"
                      }`}
                    >
                      {aiAnalysis.bias} · {aiAnalysis.confidence}% CONFIDENCE
                    </span>
                    <span className="mono text-muted" style={{ fontSize: 11 }}>
                      RSI {aiAnalysis.rsi ?? "-"} · ATR {aiAnalysis.atr_pips ?? "-"}p
                    </span>
                  </div>

                  <div style={{ fontSize: 12, lineHeight: 1.45 }}>{aiAnalysis.summary}</div>

                  {aiAnalysis.signals.length > 0 && (
                    <div
                      style={{
                        background: "var(--bg-input)",
                        border: "1px solid var(--border)",
                        borderRadius: 7,
                        padding: "7px 9px",
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                        fontSize: 11,
                      }}
                    >
                      {aiAnalysis.signals.slice(0, 3).map((sig, i) => (
                        <div key={i} className="text-muted">
                          • {sig}
                        </div>
                      ))}
                    </div>
                  )}

                  {aiAnalysis.mtf_zones && aiAnalysis.mtf_zones.length > 0 && (
                    <div
                      style={{
                        background: "var(--bg-input)",
                        border: "1px solid var(--border)",
                        borderRadius: 7,
                        padding: "7px 9px",
                        fontSize: 11,
                      }}
                    >
                      <div
                        className="row between"
                        style={{ marginBottom: 5, color: "var(--amber)", fontWeight: 700 }}
                      >
                        <span>Supply Zones &amp; Volume (MTF)</span>
                        <span className="text-muted" style={{ fontWeight: 500 }}>
                          Vol vs 20-Avg
                        </span>
                      </div>
                      <div style={{ display: "flex", flexDirection: "column", gap: 4 }} className="mono">
                        {aiAnalysis.mtf_zones.map((z) => (
                          <div key={z.timeframe} className="row between">
                            <span
                              style={{
                                width: 32,
                                fontWeight: 700,
                                color: z.timeframe === timeframe ? "var(--amber)" : "var(--text-primary)",
                              }}
                            >
                              {z.timeframe}
                            </span>
                            <span className="text-red">
                              {z.supply_low}–{z.supply_high}
                            </span>
                            <span
                              className={
                                z.volume_state === "HIGH"
                                  ? "text-green"
                                  : z.volume_state === "LOW"
                                  ? "text-muted"
                                  : "text-amber"
                              }
                            >
                              {z.last_volume} ({z.volume_ratio}x {z.volume_state})
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {aiAnalysis.setup && (
                    <div
                      style={{
                        background: "rgba(59, 130, 246, 0.08)",
                        border: "1px solid rgba(59, 130, 246, 0.3)",
                        borderRadius: 8,
                        padding: "8px 10px",
                      }}
                    >
                      <div className="row between" style={{ marginBottom: 6 }}>
                        <strong className="mono" style={{ fontSize: 12 }}>
                          AI Setup: {aiAnalysis.setup.side} {aiAnalysis.setup.safe_lot} lot
                        </strong>
                        <span className="badge badge-blue">R:R {aiAnalysis.setup.rr}</span>
                      </div>
                      <div className="row between mono text-muted" style={{ fontSize: 11, marginBottom: 8 }}>
                        <span>SL: {aiAnalysis.setup.sl_pips}p ({aiAnalysis.setup.sl_price})</span>
                        <span>TP: {aiAnalysis.setup.tp_pips}p ({aiAnalysis.setup.tp_price})</span>
                      </div>
                      <button
                        className="btn-primary btn-sm"
                        style={{ width: "100%" }}
                        onClick={applyAiSetup}
                      >
                        Apply Setup to Order Ticket
                      </button>
                    </div>
                  )}

                  <div
                    style={{
                      fontSize: 11,
                      padding: "6px 8px",
                      borderRadius: 6,
                      background: "var(--amber-soft)",
                      color: "#fde68a",
                      border: "1px solid rgba(255, 176, 32, 0.25)",
                    }}
                  >
                    <strong>Coach:</strong> {aiAnalysis.coach_note}
                  </div>

                  {/* AI Command Chat */}
                  <div
                    style={{
                      marginTop: 4,
                      padding: "8px 9px",
                      borderRadius: 8,
                      background: "var(--bg-input)",
                      border: "1px solid var(--border-strong)",
                    }}
                  >
                    <div className="row between" style={{ marginBottom: 6 }}>
                      <strong style={{ fontSize: 11, color: "var(--amber)" }}>
                        AI Trade Command Chat
                      </strong>
                      <div className="row" style={{ gap: 4 }}>
                        <button
                          className="btn-ghost btn-sm"
                          style={{ padding: "2px 6px", fontSize: 10 }}
                          onClick={() => submitAiCommand("move sl to breakeven")}
                        >
                          BE SL
                        </button>
                        <button
                          className="btn-ghost btn-sm"
                          style={{ padding: "2px 6px", fontSize: 10 }}
                          onClick={() => submitAiCommand("close profitable")}
                        >
                          Close +$
                        </button>
                      </div>
                    </div>

                    <div
                      style={{
                        maxHeight: 90,
                        overflowY: "auto",
                        display: "flex",
                        flexDirection: "column",
                        gap: 4,
                        marginBottom: 6,
                        fontSize: 11,
                      }}
                    >
                      {aiChatMessages.map((m, i) => (
                        <div
                          key={i}
                          style={{
                            color: m.role === "user" ? "#9bb3ff" : "var(--text-primary)",
                          }}
                        >
                          <strong>{m.role === "user" ? "You:" : "AI:"}</strong> {m.text}
                        </div>
                      ))}
                    </div>

                    <div className="row" style={{ gap: 6 }}>
                      <input
                        placeholder="e.g. set tp to all my positions to 3799.92"
                        value={aiChatInput}
                        onChange={(e) => setAiChatInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") submitAiCommand();
                        }}
                      />
                      <button className="btn-ai btn-sm" onClick={() => submitAiCommand()}>
                        Run
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </section>

          {/* Prop-Firm Risk Guard */}
          <section className="panel">
            <div className="panel-header">
              <span className="panel-title">
                <ShieldAlert size={15} color="#f59e0b" /> Prop-Firm Risk Guard
              </span>
              <span className={`badge ${risk?.is_locked_out ? "badge-red" : "badge-green"}`}>
                {risk?.is_locked_out ? "LOCKED" : "ACTIVE"}
              </span>
            </div>
            <div className="panel-body">
              <div className="row between" style={{ marginBottom: 6 }}>
                <span className="text-muted">Daily Drawdown Used</span>
                <span className="mono">
                  <strong>{(risk?.daily_drawdown_pct ?? 0).toFixed(2)}%</strong> /{" "}
                  {(risk?.daily_limit_pct ?? 3.5).toFixed(2)}%
                </span>
              </div>
              <div className="progress-track" style={{ marginBottom: 10 }}>
                <div
                  className="progress-fill"
                  style={{
                    width: `${ddRatio}%`,
                    background:
                      ddRatio >= 85 ? "var(--red)" : ddRatio >= 55 ? "var(--amber)" : "var(--green)",
                  }}
                />
              </div>

              <div className="row between" style={{ marginBottom: 6, fontSize: 12 }}>
                <span className="text-muted">Day-Start Balance</span>
                <span className="mono">${fmtMoney(risk?.day_start_balance ?? 0)}</span>
              </div>
              <div className="row between" style={{ marginBottom: 6, fontSize: 12 }}>
                <span className="text-muted">Remaining Daily Buffer</span>
                <span className="mono text-green">
                  ${fmtMoney(risk?.remaining_daily_buffer_usd ?? 0)} (
                  {(risk?.remaining_daily_buffer_pct ?? 0).toFixed(2)}%)
                </span>
              </div>
              <div className="row between" style={{ marginBottom: 12, fontSize: 12 }}>
                <span className="text-muted">Overall Drawdown</span>
                <span className="mono">
                  {(risk?.overall_drawdown_pct ?? 0).toFixed(2)}% /{" "}
                  {(risk?.max_overall_drawdown_pct ?? 8).toFixed(2)}%
                </span>
              </div>

              <div className="row" style={{ gap: 8 }}>
                <div className="field" style={{ flex: 1 }}>
                  <label>Daily Guard %</label>
                  <input
                    type="number"
                    step="0.1"
                    value={dailyLimitInput}
                    onChange={(e) => setDailyLimitInput(e.target.value)}
                  />
                </div>
                <div className="field" style={{ flex: 1 }}>
                  <label>Max Overall %</label>
                  <input
                    type="number"
                    step="0.5"
                    value={maxOverallInput}
                    onChange={(e) => setMaxOverallInput(e.target.value)}
                  />
                </div>
                <div className="field" style={{ width: 76 }}>
                  <label>Max Pos</label>
                  <input
                    type="number"
                    step="1"
                    value={maxPosInput}
                    onChange={(e) => setMaxPosInput(e.target.value)}
                  />
                </div>
              </div>

              <label className="row" style={{ marginBottom: 6, fontSize: 12, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={autoCloseInput}
                  onChange={(e) => setAutoCloseInput(e.target.checked)}
                  style={{ width: "auto" }}
                />
                Auto-close all positions on daily limit breach
              </label>

              <label className="row" style={{ marginBottom: 12, fontSize: 12, cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={lockoutInput}
                  onChange={(e) => setLockoutInput(e.target.checked)}
                  style={{ width: "auto" }}
                />
                Lockout manual &amp; bot trading until next day
              </label>

              <div className="row" style={{ gap: 8 }}>
                <button className="btn-primary" style={{ flex: 1 }} onClick={saveRiskRules}>
                  Save Risk Rules
                </button>
                <button className="btn-ghost" onClick={resetDayBalance}>
                  Reset Day
                </button>
              </div>

              {account?.mode === "simulator" && (
                <button
                  className="btn-danger btn-sm"
                  style={{ width: "100%", marginTop: 8 }}
                  onClick={simulateLoss}
                >
                  Test Breach: Simulate -$5,000 Loss
                </button>
              )}
            </div>
          </section>

          {/* Automated Strategy Runner */}
          <section className="panel">
            <div className="panel-header">
              <span className="panel-title">
                <Bot size={15} color="#ffb020" /> Automated Strategies (AI)
              </span>
              <div className="row" style={{ gap: 6 }}>
                <button className="btn-ai btn-sm" onClick={createAiBotForSymbol} title="Create AI Confluence Bot for active symbol">
                  <Sparkles size={12} /> + AI Bot
                </button>
                <button className="btn-ghost btn-sm" onClick={() => setShowNewStratModal(true)}>
                  <Plus size={13} /> Add
                </button>
              </div>
            </div>
            <div className="panel-body" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {strategies.map((rt) => {
                const c = rt.config;
                const isRunning = rt.status === "running";
                return (
                  <div key={c.id} className="strategy-card">
                    <div className="row between">
                      <div className="row" style={{ gap: 6 }}>
                        <strong>{c.name}</strong>
                        {c.strategy_type === "ai_confluence" && (
                          <span className="badge badge-amber">AI</span>
                        )}
                      </div>
                      <span
                        className={`badge ${
                          isRunning
                            ? "badge-green"
                            : rt.status === "paused_risk"
                            ? "badge-red"
                            : "badge-blue"
                        }`}
                      >
                        {rt.status.toUpperCase()}
                      </span>
                    </div>
                    <div className="row between text-muted mono" style={{ fontSize: 11 }}>
                      <span>
                        {c.symbol} · {c.timeframe} · {c.volume} lot
                      </span>
                      <span>
                        SL {c.sl_pips}p / TP {c.tp_pips}p
                      </span>
                    </div>
                    <div className="row between text-muted" style={{ fontSize: 11 }}>
                      <span>Signal: {rt.last_signal ?? "—"}</span>
                      <span>Trades: {rt.trades_executed}</span>
                    </div>
                    {rt.last_error && (
                      <div className="text-red" style={{ fontSize: 11 }}>
                        {rt.last_error}
                      </div>
                    )}
                    <div className="row" style={{ gap: 6, marginTop: 4 }}>
                      {isRunning ? (
                        <button
                          className="btn-danger btn-sm"
                          style={{ flex: 1 }}
                          onClick={() => toggleStrategy(c.id, false)}
                        >
                          <Square size={12} /> Stop
                        </button>
                      ) : (
                        <button
                          className="btn-primary btn-sm"
                          style={{ flex: 1 }}
                          disabled={risk?.is_locked_out}
                          onClick={() => toggleStrategy(c.id, true)}
                        >
                          <Play size={12} /> Start Bot
                        </button>
                      )}
                      <button
                        className="btn-ghost btn-sm"
                        onClick={() => deleteStrategy(c.id)}
                        title="Delete strategy"
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        </div>
      </main>

      {/* AI Helper Action Confirmation Pop-up */}
      {pendingConfirm && (
        <div className="modal-backdrop" style={{ zIndex: 70 }}>
          <div className="modal-card" style={{ maxWidth: 460 }}>
            <div className="row between" style={{ marginBottom: 10 }}>
              <div className="row" style={{ gap: 8 }}>
                <Sparkles
                  size={18}
                  color={
                    pendingConfirm.severity === "red"
                      ? "#ff2e63"
                      : pendingConfirm.severity === "green"
                      ? "#00ff9d"
                      : "#ffb020"
                  }
                />
                <strong style={{ fontSize: 14 }}>{pendingConfirm.title}</strong>
              </div>
              <button className="btn-ghost btn-sm" onClick={() => setPendingConfirm(null)}>
                <X size={14} />
              </button>
            </div>

            <div
              className="mono"
              style={{
                padding: "8px 10px",
                borderRadius: 8,
                background: "var(--bg-input)",
                border: "1px solid var(--border)",
                fontSize: 12,
                marginBottom: 12,
              }}
            >
              {pendingConfirm.summary}
            </div>

            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: 7,
                marginBottom: 16,
                fontSize: 12,
              }}
            >
              {pendingConfirm.questions.map((q, idx) => (
                <div
                  key={idx}
                  className="row"
                  style={{
                    alignItems: "flex-start",
                    padding: "7px 9px",
                    borderRadius: 7,
                    background: q.startsWith("WARNING")
                      ? "var(--red-soft)"
                      : "rgba(255, 176, 32, 0.1)",
                    border: q.startsWith("WARNING")
                      ? "1px solid rgba(255, 46, 99, 0.4)"
                      : "1px solid rgba(255, 176, 32, 0.3)",
                  }}
                >
                  <AlertTriangle
                    size={14}
                    color={q.startsWith("WARNING") ? "#ff2e63" : "#ffb020"}
                    style={{ marginTop: 2, flexShrink: 0 }}
                  />
                  <span>{q}</span>
                </div>
              ))}
            </div>

            <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
              <button className="btn-ghost" onClick={() => setPendingConfirm(null)}>
                Cancel
              </button>
              <button
                className={pendingConfirm.severity === "red" ? "btn-sell" : "btn-primary"}
                style={{ flex: "none", padding: "8px 14px" }}
                onClick={async () => {
                  const fn = pendingConfirm.onConfirm;
                  setPendingConfirm(null);
                  await fn();
                }}
              >
                {pendingConfirm.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Omo 2-Step Prop-Firm Rules Pop-up Modal */}
      {showRulesModal && (
        <div className="modal-backdrop">
          <div className="modal-card" style={{ maxWidth: 520 }}>
            <div className="row between" style={{ marginBottom: 12 }}>
              <div className="row">
                <BookOpen size={18} color="#f59e0b" />
                <strong style={{ fontSize: 15 }}>
                  {rules?.firm_name ?? "Omo 2-Step"} (${fmtMoney(rules?.account_size ?? 2000)}) Rules
                </strong>
              </div>
              <button className="btn-ghost btn-sm" onClick={() => setShowRulesModal(false)}>
                <X size={14} />
              </button>
            </div>

            <div className="rules-grid mono">
              <div className="rule-box">
                <div className="rule-box-label">Phase 1 Target</div>
                <div className="rule-box-value text-green">
                  {rules?.phase1_target_pct ?? 6}% ($120)
                </div>
              </div>
              <div className="rule-box">
                <div className="rule-box-label">Phase 2 Target</div>
                <div className="rule-box-value text-green">
                  {rules?.phase2_target_pct ?? 8}% ($160)
                </div>
              </div>
              <div className="rule-box">
                <div className="rule-box-label">Daily Loss Limit</div>
                <div className="rule-box-value text-amber">
                  {rules?.daily_loss_pct ?? 4}% ($80)
                </div>
              </div>
              <div className="rule-box">
                <div className="rule-box-label">Max Overall Loss</div>
                <div className="rule-box-value text-red">
                  {rules?.max_loss_pct ?? 8}% ($160)
                </div>
              </div>
              <div className="rule-box">
                <div className="rule-box-label">Profit Split</div>
                <div className="rule-box-value text-primary">
                  {rules?.profit_split_pct ?? 80}%
                </div>
              </div>
              <div className="rule-box">
                <div className="rule-box-label">Funded Payout</div>
                <div className="rule-box-value" style={{ fontSize: 12 }}>
                  {rules?.payout_frequency ?? "10 business days"}
                </div>
              </div>
            </div>

            <div className="field">
              <label>Current Challenge Phase</label>
              <div className="pill-tabs" style={{ width: "100%" }}>
                {(["Phase 1", "Phase 2", "Funded"] as const).map((p) => (
                  <button
                    key={p}
                    className={`pill-tab ${
                      (rules?.current_phase ?? "Phase 1") === p ? "active" : ""
                    }`}
                    style={{ flex: 1 }}
                    onClick={() => updatePhase(p)}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>

            <div
              style={{
                background: "var(--bg-input)",
                border: "1px solid var(--border)",
                borderRadius: 8,
                padding: "10px 12px",
                display: "flex",
                flexDirection: "column",
                gap: 6,
                marginBottom: 14,
              }}
            >
              {(rules?.trading_guidelines ?? []).map((g, idx) => (
                <div key={idx} className="row" style={{ alignItems: "flex-start", fontSize: 12 }}>
                  <CheckCircle2 size={14} color="#00ff9d" style={{ marginTop: 2, flexShrink: 0 }} />
                  <span>{g}</span>
                </div>
              ))}
            </div>

            <div
              style={{
                background: "rgba(255, 176, 32, 0.12)",
                border: "1px solid rgba(255, 176, 32, 0.45)",
                borderRadius: 9,
                padding: "10px 12px",
                marginBottom: 14,
                fontSize: 12,
                lineHeight: 1.45,
              }}
            >
              <div className="row" style={{ gap: 6, marginBottom: 4, color: "#ffb020", fontWeight: 700 }}>
                <Sparkles size={14} /> Best Next Plan to Execute
              </div>
              {challengeStats.hardDailyLeft < 20 ? (
                <div>
                  <strong>1. Stop trading for today</strong> — you only have{" "}
                  <strong className="text-red">${fmtMoney(challengeStats.hardDailyLeft)}</strong> left before
                  the -$80 disqualification limit.
                  <br />
                  <strong>2. Tomorrow after rollover:</strong> risk{" "}
                  <strong>
                    ${fmtMoney(challengeStats.safeRiskLow)}–${fmtMoney(challengeStats.safeRiskHigh)}
                  </strong>{" "}
                  (0.25%–0.50%, ~0.01–0.02 lot) with strict <strong>1:2 R:R</strong> SL/TP on{" "}
                  <strong>XAUUSD / EURUSD</strong> (max 2–3 high-conviction AI setups/day) to climb steadily
                  toward <strong>${fmtMoney(challengeStats.base + challengeStats.targetUsd)}</strong>.
                </div>
              ) : (
                <div>
                  <strong>1. Risk sizing:</strong> keep each trade at{" "}
                  <strong>
                    ${fmtMoney(challengeStats.safeRiskLow)}–${fmtMoney(challengeStats.safeRiskHigh)}
                  </strong>{" "}
                  (0.25%–0.50%) using Auto-Size Lot or the <strong>AI Confluence Bot</strong>.
                  <br />
                  <strong>2. Target focus:</strong> you need{" "}
                  <strong className="text-green">+${fmtMoney(challengeStats.toTarget)}</strong> to pass{" "}
                  {challengeStats.phase} while staying above the{" "}
                  <strong className="text-red">${fmtMoney(challengeStats.maxLossFloor)}</strong> max floor.
                </div>
              )}
            </div>

            <button
              className="btn-primary"
              style={{ width: "100%", padding: "10px" }}
              onClick={() => setShowRulesModal(false)}
            >
              I Remember the Rules — Enter Terminal
            </button>
          </div>
        </div>
      )}

      {/* MT5 Connection Modal */}
      {showMt5Modal && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="row between" style={{ marginBottom: 14 }}>
              <strong>MT5 Terminal Connection</strong>
              <button className="btn-ghost btn-sm" onClick={() => setShowMt5Modal(false)}>
                <X size={14} />
              </button>
            </div>

            <div className="field">
              <label>Connection Mode</label>
              <select
                value={mt5Cfg.mode}
                onChange={(e) =>
                  setMt5Cfg({ ...mt5Cfg, mode: e.target.value as MT5Config["mode"] })
                }
              >
                <option value="auto">Auto (Use MT5 if open, else Simulator)</option>
                <option value="mt5">MT5 Live Only</option>
                <option value="simulator">Local Simulator Only</option>
              </select>
            </div>

            <div className="field">
              <label>MT5 Terminal Path (optional, e.g. C:\Program Files\MetaTrader 5\terminal64.exe)</label>
              <input
                placeholder="Leave blank if MT5 is already running"
                value={mt5Cfg.terminal_path ?? ""}
                onChange={(e) => setMt5Cfg({ ...mt5Cfg, terminal_path: e.target.value || null })}
              />
            </div>

            <div className="row" style={{ gap: 8 }}>
              <div className="field" style={{ flex: 1 }}>
                <label>Login (optional)</label>
                <input
                  type="number"
                  placeholder="Account #"
                  value={mt5Cfg.login ?? ""}
                  onChange={(e) =>
                    setMt5Cfg({ ...mt5Cfg, login: e.target.value ? Number(e.target.value) : null })
                  }
                />
              </div>
              <div className="field" style={{ flex: 1 }}>
                <label>Server (optional)</label>
                <input
                  placeholder="PropFirm-Live"
                  value={mt5Cfg.server ?? ""}
                  onChange={(e) => setMt5Cfg({ ...mt5Cfg, server: e.target.value || null })}
                />
              </div>
            </div>

            <div className="field">
              <label>Password (optional if already logged in on MT5)</label>
              <input
                type="password"
                placeholder="••••••••"
                value={mt5Cfg.password ?? ""}
                onChange={(e) => setMt5Cfg({ ...mt5Cfg, password: e.target.value || null })}
              />
            </div>

            <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
              <button className="btn-ghost" onClick={() => setShowMt5Modal(false)}>
                Cancel
              </button>
              <button className="btn-primary" onClick={saveMt5Connection}>
                Connect &amp; Save
              </button>
            </div>
          </div>
        </div>
      )}

      {/* New Strategy Modal */}
      {showNewStratModal && (
        <div className="modal-backdrop">
          <div className="modal-card">
            <div className="row between" style={{ marginBottom: 14 }}>
              <strong>New Automated Strategy</strong>
              <button className="btn-ghost btn-sm" onClick={() => setShowNewStratModal(false)}>
                <X size={14} />
              </button>
            </div>

            <div className="field">
              <label>Strategy Name</label>
              <input
                value={newStrat.name}
                onChange={(e) => setNewStrat({ ...newStrat, name: e.target.value })}
              />
            </div>

            <div className="row" style={{ gap: 8 }}>
              <div className="field" style={{ flex: 1 }}>
                <label>Algorithm</label>
                <select
                  value={newStrat.strategy_type}
                  onChange={(e) =>
                    setNewStrat({
                      ...newStrat,
                      strategy_type: e.target.value as StrategyConfig["strategy_type"],
                    })
                  }
                >
                  <option value="ai_confluence">AI Multi-Factor Confluence</option>
                  <option value="ema_rsi">EMA Crossover + RSI</option>
                  <option value="breakout">15-Bar Range Breakout</option>
                </select>
              </div>
              <div className="field" style={{ flex: 1 }}>
                <label>Symbol</label>
                <select
                  value={newStrat.symbol}
                  onChange={(e) => setNewStrat({ ...newStrat, symbol: e.target.value })}
                >
                  {symbols.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="row" style={{ gap: 8 }}>
              <div className="field" style={{ flex: 1 }}>
                <label>Timeframe</label>
                <select
                  value={newStrat.timeframe}
                  onChange={(e) =>
                    setNewStrat({
                      ...newStrat,
                      timeframe: e.target.value as StrategyConfig["timeframe"],
                    })
                  }
                >
                  {TIMEFRAMES.map((tf) => (
                    <option key={tf} value={tf}>
                      {tf}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field" style={{ flex: 1 }}>
                <label>Lot Size</label>
                <input
                  type="number"
                  step="0.01"
                  value={newStrat.volume}
                  onChange={(e) =>
                    setNewStrat({ ...newStrat, volume: parseFloat(e.target.value) || 0.01 })
                  }
                />
              </div>
            </div>

            <div className="row" style={{ gap: 8 }}>
              <div className="field" style={{ flex: 1 }}>
                <label>SL (Pips)</label>
                <input
                  type="number"
                  value={newStrat.sl_pips}
                  onChange={(e) =>
                    setNewStrat({ ...newStrat, sl_pips: parseFloat(e.target.value) || 20 })
                  }
                />
              </div>
              <div className="field" style={{ flex: 1 }}>
                <label>TP (Pips)</label>
                <input
                  type="number"
                  value={newStrat.tp_pips}
                  onChange={(e) =>
                    setNewStrat({ ...newStrat, tp_pips: parseFloat(e.target.value) || 40 })
                  }
                />
              </div>
            </div>

            <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
              <button className="btn-ghost" onClick={() => setShowNewStratModal(false)}>
                Cancel
              </button>
              <button className="btn-primary" onClick={createStrategy}>
                Create Strategy
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
