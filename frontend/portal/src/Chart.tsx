import { useEffect, useRef, useState } from "react";
import type { ChartCandle } from "./protocol";
import type { Locale } from "./i18n";
import { dictionary } from "./i18n";
import type { FreshnessStatus } from "./freshness";

/** Display-only float conversion at the canvas boundary; never returns a financial operand. */
function plotted(value: string): number {
  const result = Number(value);
  if (!Number.isFinite(result) || result < 0) throw new Error("CHART_DISPLAY_REFUSED");
  return result;
}

export function CandleChart({ candles, currentStatus, locale }: { candles: readonly ChartCandle[]; currentStatus: FreshnessStatus; locale: Locale }) {
  const holder = useRef<HTMLDivElement>(null);
  const [refused, setRefused] = useState(false);
  const t = dictionary(locale);
  useEffect(() => {
    const container = holder.current;
    const displayed = candles.filter(candle => candle.closed || currentStatus === "fresh");
    if (container === null || displayed.length === 0) return;
    let disposed = false;
    let destroy: (() => void) | undefined;
    setRefused(false);
    void import("lightweight-charts").then(library => {
      if (disposed) return;
      const priceData = displayed.map(candle => ({
        time: Number(candle.openMs / 1000n) as import("lightweight-charts").UTCTimestamp,
        open: plotted(candle.open), high: plotted(candle.high), low: plotted(candle.low), close: plotted(candle.close),
      }));
      if (priceData.some(bar => bar.low > Math.min(bar.open, bar.close) || bar.high < Math.max(bar.open, bar.close))) throw new Error("CHART_DISPLAY_REFUSED");
      const chart = library.createChart(container, {
        autoSize: true,
        layout: { background: { type: library.ColorType.Solid, color: "#ffffff" }, textColor: "#3d4a43", attributionLogo: true },
        grid: { vertLines: { color: "#f2f3ee" }, horzLines: { color: "#f2f3ee" } },
        timeScale: { timeVisible: true, secondsVisible: false },
        localization: { locale: locale === "ar" ? "ar-SA-u-nu-latn-ca-gregory" : "en-GB" },
        rightPriceScale: { borderColor: "#e4e8df" },
      });
      destroy = () => chart.remove();
      const series = chart.addSeries(library.CandlestickSeries, {
        upColor: "#18744c", downColor: "#b13d3d", borderVisible: false,
        wickUpColor: "#18744c", wickDownColor: "#b13d3d",
      });
      series.setData(priceData);
      chart.timeScale().fitContent();
    }).catch(() => { destroy?.(); destroy = undefined; if (!disposed) setRefused(true); });
    return () => { disposed = true; destroy?.(); };
  }, [candles, currentStatus, locale]);
  return <figure className="chart-figure">
    {!candles.some(candle => candle.closed || currentStatus === "fresh") ? <p className="empty">{t.chartEmpty}</p> : <>
      <div className="candle-chart" dir="ltr" role="img" aria-label={currentStatus === "fresh" ? t.minuteChart : t.closedHistory} ref={holder} />
      {refused && <p className="message error">{t.chartRefused}</p>}
    </>}
    <figcaption>{t.chartApprox} <a href="https://www.tradingview.com/" target="_blank" rel="noopener noreferrer">{t.chartAttribution}</a></figcaption>
  </figure>;
}
