# 🛡️ PropGuard MT5 — Local Live Trading Terminal & Risk Guard

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-WebSockets-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18_TypeScript-61DAFB?style=for-the-badge&logo=react&logoColor=black)
![MetaTrader 5](https://img.shields.io/badge/MetaTrader_5-Live_Bridge-FFB020?style=for-the-badge)
![Any Account](https://img.shields.io/badge/Account_Size-Any_MT5_Balance-00FF9D?style=for-the-badge)

A local, real-time **MetaTrader 5 (MT5)** trading terminal, automated risk guardian, multi-scenario AI market analyst, and strategy runner built with **FastAPI**, **Python `MetaTrader5`**, **React**, **TypeScript**, and **TradingView Lightweight Charts**.

Designed to work with **any MT5 account size** (live, demo, or simulated), PropGuard MT5 scales all drawdown percentages, profit targets, and position sizing dynamically from your connected account's live balance and equity.

---

## ✨ Key Features

### 📡 1. Live MetaTrader 5 Bridge & Window Mirror
- 🔌 **Direct MT5 Connection (`mt5_bridge.py`)**: Connects to your running local `terminal64.exe` via the official Python `MetaTrader5` package for live balance, equity, margin, ticks, candlesticks (`M1`–`H4`), open positions, and market order execution.
- 🧪 **Simulator Fallback**: Automatically falls back to a local market simulator when MT5 is closed or in `Simulator` mode so you can test strategies and risk lockouts safely.
- 🖥️ **Live MT5 Desktop Window Mirror (`window_mirror.py`)**: Streams your running `terminal64.exe` window directly into the dashboard (**MT5 Live Terminal** view) with a 1-click **Open / Focus MT5** button and a toggle to the interactive **Price Chart**.

### 🛡️ 2. Automated Risk Guard (`risk_manager.py`)
- 🚨 **Daily Drawdown Auto-Close & Lockout**: Tracks live floating equity against `day_start_balance` (with configurable UTC rollover) for any account balance.
- 🎯 **Configurable Safety Limits**: Set your own daily drawdown %, max overall drawdown %, and max open positions—when breached, PropGuard automatically closes open positions, pauses active bots, and locks trading until reset or next-day rollover.
- 📋 **Rules & Survival Bar**: Startup **Rules Modal** with a dynamic **Best Next Plan to Execute** summary, plus a top-right scrollable bar showing your daily floor, max loss floor, and safe risk-per-trade range (`0.25%–0.50%`).

### 🧠 3. Multi-Scenario AI Integration (`ai_analyzer.py` & `strategy_engine.py`)
- 📊 **AI Market & Risk Analyst**: Scores live candles using EMA `9/21/50` alignment, RSI(`14`), ATR(`14`) volatility, spread-to-ATR ratio, and 14-bar swing breakouts to produce a Bullish/Bearish/Neutral bias, confidence %, and a `1:2` R:R trade setup with risk-based lot sizing.
- 🧱 **Multi-Timeframe Supply Zones & Volume (`M1`–`H4`)**: Scans `M1`, `M5`, `M15`, `H1`, and `H4` to identify bearish supply origins and compare live tick volume against the 20-bar average (`HIGH` / `NORMAL` / `LOW`).
- 📈 **AI Chart Drawings & 1-Week H4 Forecast (`CandleChart.tsx`)**: Draws Support/Resistance (`S1/S2`, `R1/R2`), AI Trendlines, live open position Entry/TP/SL lines, and a 42-bar (`+7 days`) projected H4 trajectory with ATR confidence bands.
- 🤖 **AI Multi-Factor Confluence Bot (`ai_confluence`)**: Automated strategy that only enters when multi-factor confluence reaches high conviction (`>= 70%`), alongside `ema_rsi` and `breakout` strategies.
- 💬 **AI Helper Confirmation Pop-ups**: Prompts contextual reminder questions before placing orders, closing/flattening positions, applying AI setups, changing risk rules, unlocking lockouts, or starting bots.

### 📰 4. Live News & Neon Deep Indigo UI
- 🌍 **Myfxbook Live News (`news_feed.py`)**: Streams latest forex headlines from Myfxbook RSS (`GET /api/news`).
- 🎨 **Deep Indigo & Neon Amber Theme**: Styled with `#1E2A44` / `#0B1120` surfaces, `#FFB020` neon amber accents, neon mint/rose trading cues, and a multi-colour **LED trading quotes scroller** in the top-right header.

---

## 📁 Project Structure

```text
d:\Trading Bot\
├── 🚀 start.ps1                  # One-command launcher for backend + frontend
├── 📖 README.md
├── ⚙️ backend\
│   ├── main.py                   # FastAPI REST + WebSocket (/ws) server
│   ├── mt5_bridge.py             # Live MT5 IPC bridge + Simulator fallback
│   ├── risk_manager.py           # Daily drawdown auto-close & lockout engine
│   ├── strategy_engine.py        # AI Confluence, EMA+RSI, and Breakout bots
│   ├── ai_analyzer.py            # Market bias, S/R, trendline, H4 1W forecast & MTF supply/volume
│   ├── window_mirror.py          # Windows MT5 terminal64.exe MJPEG capture & focus
│   ├── news_feed.py              # Myfxbook RSS live news fetcher
│   ├── config.py                 # Persistent JSON config loader/saver
│   ├── models.py                 # Pydantic schemas & default risk settings
│   └── requirements.txt
└── 💻 frontend\
    ├── package.json
    ├── vite.config.ts
    └── src\
        ├── App.tsx               # Main terminal, AI helper modals, risk guard, LED scroller
        ├── types.ts              # TypeScript interfaces
        ├── index.css             # Deep Indigo + Neon Amber theme
        └── components\
            └── CandleChart.tsx   # Lightweight Charts + AI overlays + live TP/SL lines
```

---

## ⚡ Quick Start

1. 🟢 **Open MetaTrader 5** (`terminal64.exe`), log into your MT5 account, and enable **Algo Trading** in the MT5 toolbar.
2. 🚀 **Launch PropGuard MT5** in PowerShell:
   ```powershell
   powershell -ExecutionPolicy Bypass -File "d:\Trading Bot\start.ps1"
   ```
3. 🌐 **Open the Dashboard**: Visit `http://localhost:5173` in your browser.

---

## ⚠️ Disclaimer

> **Not Financial Advice — Trade at Your Own Risk.**  
> I am not a financial advisor, and this project is provided strictly for educational, informational, and personal automation purposes. Leveraged trading (Forex, Metals/XAUUSD, Indices, etc.) carries a high level of risk and may result in the loss of capital. Use this software entirely at your own risk, and always test in **Simulator** or on a **Demo** account before running live.
