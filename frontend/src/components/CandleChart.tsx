import { useEffect, useRef } from "react";
import {
  createChart,
  IChartApi,
  IPriceLine,
  ISeriesApi,
  LineStyle,
  UTCTimestamp,
} from "lightweight-charts";
import { Candle, ChartOverlays, PositionInfo } from "../types";

interface Props {
  candles: Candle[];
  digits: number;
  overlays?: ChartOverlays | null;
  showAiOverlays?: boolean;
  positions?: PositionInfo[];
}

export function CandleChart({
  candles,
  digits,
  overlays,
  showAiOverlays = true,
  positions = [],
}: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const trendSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const forecastSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const forecastUpperRef = useRef<ISeriesApi<"Line"> | null>(null);
  const forecastLowerRef = useRef<ISeriesApi<"Line"> | null>(null);
  const priceLinesRef = useRef<IPriceLine[]>([]);
  const posLinesRef = useRef<IPriceLine[]>([]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      layout: {
        background: { color: "#0b1120" },
        textColor: "#a5b4cf",
      },
      grid: {
        vertLines: { color: "rgba(255, 176, 32, 0.06)" },
        horzLines: { color: "rgba(255, 176, 32, 0.06)" },
      },
      crosshair: {
        mode: 0,
      },
      rightPriceScale: {
        borderColor: "rgba(255, 176, 32, 0.25)",
      },
      timeScale: {
        borderColor: "rgba(255, 176, 32, 0.25)",
        timeVisible: true,
        secondsVisible: false,
        rightOffset: 10,
      },
      width: el.clientWidth,
      height: 360,
    });

    const series = chart.addCandlestickSeries({
      upColor: "#00ff9d",
      downColor: "#ff2e63",
      borderVisible: false,
      wickUpColor: "#00ff9d",
      wickDownColor: "#ff2e63",
      priceFormat: {
        type: "price",
        precision: digits,
        minMove: Math.pow(10, -digits),
      },
    });

    const trendSeries = chart.addLineSeries({
      color: "#ffb020",
      lineWidth: 2,
      lineStyle: LineStyle.Solid,
      priceLineVisible: false,
      lastValueVisible: false,
      title: "AI Trend",
    });

    const forecastUpper = chart.addLineSeries({
      color: "rgba(107, 140, 255, 0.4)",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const forecastLower = chart.addLineSeries({
      color: "rgba(107, 140, 255, 0.4)",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      priceLineVisible: false,
      lastValueVisible: false,
    });

    const forecastSeries = chart.addLineSeries({
      color: "#6b8cff",
      lineWidth: 2,
      lineStyle: LineStyle.Dashed,
      priceLineVisible: true,
      lastValueVisible: true,
      title: "H4 1W Forecast",
    });

    chartRef.current = chart;
    seriesRef.current = series;
    trendSeriesRef.current = trendSeries;
    forecastSeriesRef.current = forecastSeries;
    forecastUpperRef.current = forecastUpper;
    forecastLowerRef.current = forecastLower;

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        chart.applyOptions({ width: entry.contentRect.width });
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      trendSeriesRef.current = null;
      forecastSeriesRef.current = null;
      forecastUpperRef.current = null;
      forecastLowerRef.current = null;
      priceLinesRef.current = [];
      posLinesRef.current = [];
    };
  }, []);

  useEffect(() => {
    const pf = {
      type: "price" as const,
      precision: digits,
      minMove: Math.pow(10, -digits),
    };
    seriesRef.current?.applyOptions({ priceFormat: pf });
    forecastSeriesRef.current?.applyOptions({ priceFormat: pf });
  }, [digits]);

  useEffect(() => {
    if (!seriesRef.current || candles.length === 0) return;
    const formatted = candles.map((c) => ({
      time: c.time as UTCTimestamp,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
    seriesRef.current.setData(formatted);
  }, [candles]);

  // Draw AI S/R, Trendline, and H4 1-Week Forecast
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;

    for (const pl of priceLinesRef.current) {
      series.removePriceLine(pl);
    }
    priceLinesRef.current = [];

    if (!showAiOverlays || !overlays) {
      trendSeriesRef.current?.setData([]);
      forecastSeriesRef.current?.setData([]);
      forecastUpperRef.current?.setData([]);
      forecastLowerRef.current?.setData([]);
      return;
    }

    for (const lvl of overlays.sr_levels) {
      const isRes = lvl.kind === "resistance";
      const pl = series.createPriceLine({
        price: lvl.price,
        color: isRes ? "#ff2e63" : "#00ff9d",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: lvl.label,
      });
      priceLinesRef.current.push(pl);
    }

    trendSeriesRef.current?.setData(
      overlays.trendline.map((pt) => ({
        time: pt.time as UTCTimestamp,
        value: pt.value,
      }))
    );

    forecastSeriesRef.current?.setData(
      overlays.forecast_h4.map((pt) => ({
        time: pt.time as UTCTimestamp,
        value: pt.value,
      }))
    );
    forecastUpperRef.current?.setData(
      overlays.forecast_h4.map((pt) => ({
        time: pt.time as UTCTimestamp,
        value: pt.upper,
      }))
    );
    forecastLowerRef.current?.setData(
      overlays.forecast_h4.map((pt) => ({
        time: pt.time as UTCTimestamp,
        value: pt.lower,
      }))
    );

    chartRef.current?.timeScale().fitContent();
  }, [overlays, showAiOverlays]);

  // Draw Live Open Positions (Entry, TP, SL) directly on chart
  useEffect(() => {
    const series = seriesRef.current;
    if (!series) return;

    for (const pl of posLinesRef.current) {
      series.removePriceLine(pl);
    }
    posLinesRef.current = [];

    for (const pos of positions) {
      const pnlStr = `${pos.profit >= 0 ? "+" : ""}$${pos.profit.toFixed(2)}`;
      posLinesRef.current.push(
        series.createPriceLine({
          price: pos.open_price,
          color: "#00f0ff",
          lineWidth: 2,
          lineStyle: LineStyle.Solid,
          axisLabelVisible: true,
          title: `${pos.side} ${pos.volume} (${pnlStr})`,
        })
      );

      if (pos.tp > 0) {
        posLinesRef.current.push(
          series.createPriceLine({
            price: pos.tp,
            color: "#00ff9d",
            lineWidth: 2,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: true,
            title: `TP #${pos.ticket}`,
          })
        );
      }

      if (pos.sl > 0) {
        posLinesRef.current.push(
          series.createPriceLine({
            price: pos.sl,
            color: "#ff2e63",
            lineWidth: 2,
            lineStyle: LineStyle.Dashed,
            axisLabelVisible: true,
            title: `SL #${pos.ticket}`,
          })
        );
      }
    }
  }, [positions]);

  return (
    <div style={{ position: "relative" }}>
      <div
        ref={containerRef}
        style={{
          width: "100%",
          height: "360px",
          borderRadius: "8px",
          overflow: "hidden",
          border: "1px solid rgba(0, 240, 255, 0.16)",
        }}
      />
      <div
        className="row mono"
        style={{
          marginTop: 8,
          gap: 12,
          fontSize: 11,
          color: "var(--text-secondary)",
          flexWrap: "wrap",
        }}
      >
        {showAiOverlays && overlays && (
          <>
            <span className="text-red">--- Resistance</span>
            <span className="text-green">--- Support</span>
            <span style={{ color: "#ffb020" }}>— AI Trendline</span>
            <span style={{ color: "#6b8cff" }}>--- H4 1W Forecast</span>
          </>
        )}
        {positions.length > 0 && (
          <span style={{ color: "#00f0ff" }}>
            ● {positions.length} Live Position (Entry / TP / SL)
          </span>
        )}
      </div>
    </div>
  );
}
