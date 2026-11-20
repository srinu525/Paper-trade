// src/components/CandleChart.jsx
import React, { useEffect, useRef, useState, useCallback } from 'react';
import {
  createChart,
  ColorType,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  TickMarkType,
  createSeriesMarkers,
} from 'lightweight-charts';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';
import { fetchCandles, getOrders } from '../lib/AuthClient.js';

const PAD = (n) => String(n).padStart(2, "0");
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

const UP = '#26a69a';
const DOWN = '#ef5350';

const MAX_CANDLES = 4000;

// Collapse rapid watchlist switches into a single request so a quick burst of
// clicks doesn't trip Angel One's historical API rate limit.
const SWITCH_DEBOUNCE_MS = 350;

// Convert a lightweight-charts Time (epoch seconds for our data) to a local Date,
// so time labels render in the browser's local wall-clock (IST for market data).
function toLocalDate(time) {
  const sec = typeof time === "number" ? time : Date.parse(String(time)) / 1000;
  return new Date(sec * 1000);
}

function localTimeLabel(time) {
  const d = toLocalDate(time);
  return `${PAD(d.getHours())}:${PAD(d.getMinutes())}`;
}

function localTickLabel(time, tickMarkType) {
  const d = toLocalDate(time);
  switch (tickMarkType) {
    case TickMarkType.Year:
      return String(d.getFullYear());
    case TickMarkType.Month:
      return `${MONTHS[d.getMonth()]} '${String(d.getFullYear()).slice(2)}`;
    case TickMarkType.DayOfMonth:
      return `${PAD(d.getDate())} ${MONTHS[d.getMonth()]}`;
    case TickMarkType.Time:
    default:
      return localTimeLabel(time);
  }
}

const INTERVALS = [
  { key: "ONE_MINUTE", label: "1m", maxDays: 30 },
  { key: "THREE_MINUTE", label: "3m", maxDays: 60 },
  { key: "FIVE_MINUTE", label: "5m", maxDays: 100 },
  { key: "TEN_MINUTE", label: "10m", maxDays: 100 },
  { key: "FIFTEEN_MINUTE", label: "15m", maxDays: 200 },
  { key: "THIRTY_MINUTE", label: "30m", maxDays: 200 },
  { key: "ONE_HOUR", label: "1h", maxDays: 400 },
  { key: "ONE_DAY", label: "1D", maxDays: 2000 },
];

const PERIOD_SECONDS = {
  ONE_MINUTE: 60,
  THREE_MINUTE: 180,
  FIVE_MINUTE: 300,
  TEN_MINUTE: 600,
  FIFTEEN_MINUTE: 900,
  THIRTY_MINUTE: 1800,
  ONE_HOUR: 3600,
  ONE_DAY: 86400,
};

function frameTime(d, period) {
  if (period >= 86400) {
    const local = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    return Math.floor(local.getTime() / 1000);
  }
  const s = Math.floor(d.getTime() / 1000);
  return Math.floor(s / period) * period;
}

function fmt(date) {
  return `${date.getFullYear()}-${PAD(date.getMonth() + 1)}-${PAD(date.getDate())} ${PAD(date.getHours())}:${PAD(date.getMinutes())}`;
}

function computeSMA(candles, period) {
  const out = [];
  let sum = 0;
  for (let i = 0; i < candles.length; i++) {
    sum += candles[i].close;
    if (i >= period) sum -= candles[i - period].close;
    if (i >= period - 1) out.push({ time: candles[i].time, value: +(sum / period).toFixed(2) });
  }
  return out;
}

function computeEMA(candles, period) {
  const out = [];
  const k = 2 / (period + 1);
  let ema = null;
  for (let i = 0; i < candles.length; i++) {
    const c = candles[i].close;
    ema = ema == null ? c : c * k + ema * (1 - k);
    if (i >= period - 1) out.push({ time: candles[i].time, value: +ema.toFixed(2) });
  }
  return out;
}

function rsiVal(g, l) {
  if (l === 0) return 100;
  return +(100 - 100 / (1 + g / l)).toFixed(2);
}

function computeRSI(candles, period = 14) {
  if (candles.length < period + 1) return [];
  const out = [];
  let avgGain = 0, avgLoss = 0;
  for (let i = 1; i < candles.length; i++) {
    const change = candles[i].close - candles[i - 1].close;
    const gain = Math.max(change, 0);
    const loss = Math.max(-change, 0);
    if (i <= period) {
      avgGain += gain;
      avgLoss += loss;
      if (i === period) {
        avgGain /= period;
        avgLoss /= period;
        out.push({ time: candles[i].time, value: rsiVal(avgGain, avgLoss) });
      }
    } else {
      avgGain = (avgGain * (period - 1) + gain) / period;
      avgLoss = (avgLoss * (period - 1) + loss) / period;
      out.push({ time: candles[i].time, value: rsiVal(avgGain, avgLoss) });
    }
  }
  return out;
}

function computeMomentum(candles, period = 12) {
  const out = [];
  for (let i = period; i < candles.length; i++) {
    const prev = candles[i - period].close;
    out.push({ time: candles[i].time, value: +(((candles[i].close - prev) / prev) * 100).toFixed(3) });
  }
  return out;
}

// EMA aligned to candle indexes (null before warm-up) for MACD computation
function emaArray(candles, period) {
  const out = new Array(candles.length).fill(null);
  const k = 2 / (period + 1);
  let ema = null;
  for (let i = 0; i < candles.length; i++) {
    const c = candles[i].close;
    ema = ema == null ? c : c * k + ema * (1 - k);
    if (i >= period - 1) out[i] = ema;
  }
  return out;
}

function computeMACD(candles, fast = 12, slow = 26, signal = 9) {
  const line = [];
  if (candles.length < slow) return { line, signal: [], histogram: [] };
  const emaFast = emaArray(candles, fast);
  const emaSlow = emaArray(candles, slow);
  for (let i = 0; i < candles.length; i++) {
    if (emaFast[i] != null && emaSlow[i] != null) {
      line.push({ time: candles[i].time, value: +(emaFast[i] - emaSlow[i]).toFixed(4) });
    }
  }
  const k = 2 / (signal + 1);
  let sig = null;
  const signalLine = line.map(p => {
    sig = sig == null ? p.value : (p.value * k + sig * (1 - k));
    return { time: p.time, value: +sig.toFixed(4) };
  });
  const histogram = [];
  for (let i = signal - 1; i < line.length; i++) {
    const m = line[i].value - signalLine[i - (signal - 1)].value;
    histogram.push({
      time: line[i].time,
      value: +m.toFixed(4),
      color: m >= 0 ? 'rgba(38,166,154,0.7)' : 'rgba(239,83,80,0.7)',
    });
  }
  return { line, signal: signalLine, histogram };
}

export default function CandleChart() {
  const { item, ltpMap } = useWatchlist();
  const token = typeof window !== 'undefined' ? localStorage.getItem('auth_token_v1') : null;

  const [intervalKey, setIntervalKey] = useState(() => {
    try { return localStorage.getItem('chart_interval') || "ONE_MINUTE"; } catch { return "ONE_MINUTE"; }
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [retryNonce, setRetryNonce] = useState(0);
  const [toggles, setToggles] = useState({ sma: true, ema: true, rsi: true, mom: true, macd: true });
  const [orders, setOrders] = useState([]);
  const [legendCandle, setLegendCandle] = useState(null);   // hovered candle (+ prev close)
  const [dataStamp, setDataStamp] = useState(0);            // bump to refresh header/legend

  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const seriesRefs = useRef({});
  const dataRef = useRef([]);
  const fetchSeq = useRef(0);
  const retryTimerRef = useRef(null);
  const itemRef = useRef(item);
  const intervalRef = useRef(intervalKey);
  const togglesRef = useRef(toggles);
  const ordersRef = useRef(orders);
  const ltpRef = useRef(null);

  itemRef.current = item;
  intervalRef.current = intervalKey;
  togglesRef.current = toggles;
  ordersRef.current = orders;

  // Persist the selected interval
  useEffect(() => {
    try { localStorage.setItem('chart_interval', intervalKey); } catch {}
  }, [intervalKey]);

  // ---- Create the chart + all series once ----
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#93a5c4',
        fontSize: 11,
        panes: { separatorColor: 'rgba(42, 62, 96, 0.6)', enableResize: true },
      },
      grid: {
        vertLines: { color: 'rgba(42, 62, 96, 0.35)' },
        horzLines: { color: 'rgba(42, 62, 96, 0.35)' },
      },
      rightPriceScale: { borderColor: '#1f2b46' },
      timeScale: {
        borderColor: '#1f2b46',
        timeVisible: true,
        secondsVisible: false,
        tickMarkFormatter: localTickLabel,
        rightOffset: 2,
      },
      localization: {
        timeFormatter: (time) => {
          const d = toLocalDate(time);
          return `${PAD(d.getDate())} ${MONTHS[d.getMonth()]} '${String(d.getFullYear()).slice(2)}, ${localTimeLabel(time)}`;
        },
        dateFormat: 'dd MMM \'yy',
      },
      crosshair: {
        mode: 0,
        vertLine: { color: '#5aa3e8', width: 1, style: 3 },
        horzLine: { color: '#5aa3e8', width: 1, style: 3 },
      },
    });

    const candle = chart.addSeries(CandlestickSeries, {
      upColor: UP,
      downColor: DOWN,
      borderVisible: false,
      wickUpColor: UP,
      wickDownColor: DOWN,
    });

    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: 'volume',
      priceFormat: { type: 'volume' },
      lastValueVisible: false,
      priceLineVisible: false,
    }, 1);
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.85, bottom: 0 } });

    const sma = chart.addSeries(LineSeries, {
      color: '#f5a623', lineWidth: 2, title: 'SMA 20',
      priceLineVisible: false, lastValueVisible: false,
    });

    const ema = chart.addSeries(LineSeries, {
      color: '#5aa3e8', lineWidth: 2, title: 'EMA 9',
      priceLineVisible: false, lastValueVisible: false,
    });

    const rsi = chart.addSeries(LineSeries, {
      priceScaleId: 'rsi',
      color: '#9aa8c4',
      lineWidth: 1,
      title: 'RSI 14',
      lastValueVisible: false,
      priceLineVisible: false,
      autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
    }, 2);
    rsi.priceScale().applyOptions({ scaleMargins: { top: 0.25, bottom: 0 } });
    rsi.createPriceLine({ price: 70, color: 'rgba(239,83,80,0.55)', lineStyle: 2, lineWidth: 1, title: '70' });
    rsi.createPriceLine({ price: 30, color: 'rgba(38,166,154,0.55)', lineStyle: 2, lineWidth: 1, title: '30' });

    const mom = chart.addSeries(LineSeries, {
      priceScaleId: 'mom',
      color: '#c084fc',
      lineWidth: 1.5,
      title: 'Momentum 12',
      lastValueVisible: false,
      priceLineVisible: false,
    }, 3);
    mom.priceScale().applyOptions({ scaleMargins: { top: 0.12, bottom: 0.05 } });
    mom.createPriceLine({ price: 0, color: 'rgba(147,165,196,0.45)', lineStyle: 3, lineWidth: 1, title: '0' });

    const macdHist = chart.addSeries(HistogramSeries, {
      priceScaleId: 'macd',
      priceFormat: { type: 'price' },
      lastValueVisible: false,
      priceLineVisible: false,
    }, 4);
    const macdLine = chart.addSeries(LineSeries, {
      priceScaleId: 'macd',
      color: '#6cb6ff',
      lineWidth: 2,
      title: 'MACD',
      lastValueVisible: false,
      priceLineVisible: false,
    }, 4);
    const macdSignal = chart.addSeries(LineSeries, {
      priceScaleId: 'macd',
      color: '#f5a623',
      lineWidth: 1,
      title: 'Signal',
      lastValueVisible: false,
      priceLineVisible: false,
    }, 4);
    macdHist.priceScale().applyOptions({ scaleMargins: { top: 0.2, bottom: 0 } });
    macdHist.createPriceLine({ price: 0, color: 'rgba(147,165,196,0.45)', lineStyle: 3, lineWidth: 1, title: '0' });

    // Compact fixed heights for sub-panes; candles take the rest
    const panes = chart.panes();
    panes[1]?.setHeight(60);
    panes[2]?.setHeight(70);
    panes[3]?.setHeight(70);
    panes[4]?.setHeight(90);

    const markers = createSeriesMarkers(candle, [], { fontSize: 10 });

    chartRef.current = chart;
    seriesRefs.current = { candle, volume, sma, ema, rsi, mom, macdLine, macdSignal, macdHist, markers };

    chart.subscribeCrosshairMove((param) => {
      const data = param.seriesData.get(candle);
      if (!data || param.time == null) { setLegendCandle(null); return; }
      const idx = dataRef.current.findIndex(c => c.time === Number(param.time));
      setLegendCandle({
        candle: data,
        prevClose: idx > 0 ? dataRef.current[idx - 1].close : null,
      });
    });

    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRefs.current = {};
      setLegendCandle(null);
    };
  }, []);

  // ---- Draw everything (full set) ----
  const renderAll = useCallback(() => {
    const { candle, volume, sma, ema, rsi, mom, macdLine, macdSignal, macdHist } = seriesRefs.current || {};
    if (!candle) return;
    const data = dataRef.current;
    candle.setData(data.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));
    volume?.setData(data.map(c => ({
      time: c.time,
      value: c.volume ?? 0,
      color: c.close >= c.open ? 'rgba(38,166,154,0.55)' : 'rgba(239,83,80,0.55)',
    })));
    const t = togglesRef.current || {};
    sma?.setData(t.sma ? computeSMA(data, 20) : []);
    ema?.setData(t.ema ? computeEMA(data, 9) : []);
    rsi?.setData(t.rsi ? computeRSI(data, 14) : []);
    mom?.setData(t.mom ? computeMomentum(data, 12) : []);
    const macd = t.macd ? computeMACD(data, 12, 26, 9) : { line: [], signal: [], histogram: [] };
    macdLine?.setData(macd.line);
    macdSignal?.setData(macd.signal);
    macdHist?.setData(macd.histogram);
  }, []);

  // ---- Incremental update of the forming candle (cheap per tick) ----
  const renderLive = useCallback(() => {
    const { candle, volume, sma, ema, rsi, mom, macdLine, macdSignal, macdHist } = seriesRefs.current || {};
    const data = dataRef.current;
    if (!candle || !data.length) return;
    const last = data[data.length - 1];
    candle.update({ time: last.time, open: last.open, high: last.high, low: last.low, close: last.close });
    volume?.update({
      time: last.time,
      value: last.volume ?? 0,
      color: last.close >= last.open ? 'rgba(38,166,154,0.55)' : 'rgba(239,83,80,0.55)',
    });
    const t = togglesRef.current || {};
    if (t.sma) { const a = computeSMA(data, 20); if (a.length) sma?.update(a[a.length - 1]); }
    if (t.ema) { const a = computeEMA(data, 9); if (a.length) ema?.update(a[a.length - 1]); }
    if (t.rsi) { const a = computeRSI(data, 14); if (a.length) rsi?.update(a[a.length - 1]); }
    if (t.mom) { const a = computeMomentum(data, 12); if (a.length) mom?.update(a[a.length - 1]); }
    if (t.macd) {
      const m = computeMACD(data, 12, 26, 9);
      if (m.line.length) macdLine?.update(m.line[m.line.length - 1]);
      if (m.signal.length) macdSignal?.update(m.signal[m.signal.length - 1]);
      if (m.histogram.length) macdHist?.update(m.histogram[m.histogram.length - 1]);
    }
    setDataStamp(s => s + 1);
  }, []);

  // ---- Order markers (buy/sell) on the candle series ----
  const renderMarkers = useCallback(() => {
    const { markers } = seriesRefs.current || {};
    const candles = dataRef.current;
    const sel = itemRef.current;
    if (!markers || !candles.length || !sel) { markers?.setMarkers([]); return; }
    const list = (ordersRef.current || []).filter(o =>
      o.exch_seg === sel.exch_seg &&
      String(o.instrument_token ?? o.token) === String(sel.token) &&
      !/cancel|reject/i.test(o.status || "")
    );
    const out = [];
    for (const o of list) {
      const t = o.created_at ? Date.parse(o.created_at) : NaN;
      if (!t) continue;
      const sec = Math.floor(t / 1000);
      let idx = candles.length - 1;
      while (idx >= 0 && candles[idx].time > sec) idx--;
      if (idx < 0) continue;
      const isBuy = String(o.side).toUpperCase() === 'BUY';
      out.push({
        time: candles[idx].time,
        position: isBuy ? 'belowBar' : 'aboveBar',
        color: isBuy ? UP : DOWN,
        shape: isBuy ? 'arrowUp' : 'arrowDown',
        text: `${isBuy ? 'B' : 'S'} ${o.quantity ?? ''}`.trim(),
      });
    }
    markers.setMarkers(out);
  }, []);

  // ---- Fetch candles + orders ----
  const scheduleRetry = useCallback((delayMs) => {
    clearTimeout(retryTimerRef.current);
    retryTimerRef.current = setTimeout(() => {
      retryTimerRef.current = null;
      setRetryNonce(n => n + 1);
    }, delayMs);
  }, []);

  // Auto-retry rate-limited loads with backoff
  useEffect(() => {
    if (!/rate[- ]limit|cooldown|429/i.test(error || '')) return;
    scheduleRetry(20000);
  }, [error, scheduleRetry]);

  useEffect(() => {
    if (!item || !token) { dataRef.current = []; renderAll(); return; }

    const intv = INTERVALS.find(i => i.key === intervalKey) || INTERVALS[0];
    const now = new Date();
    const from = new Date(now.getTime() - intv.maxDays * 24 * 60 * 60 * 1000);
    const seq = ++fetchSeq.current;
    const ctrl = new AbortController();

    setLoading(true);
    setError(null);

    // Debounce + cancel: switching instruments quickly should only send the
    // request for the instrument you land on, never one per click.
    const t = setTimeout(() => {
      fetchCandles(token, {
        exchange: item.exch_seg,
        symboltoken: String(item.token),
        interval: intv.key,
        fromdate: fmt(from),
        todate: fmt(now),
      }, ctrl.signal)
        .then((res) => {
          if (seq !== fetchSeq.current) return;
          const candles = (res?.candles || []).map(c => ({
            time: Math.floor(new Date(c[0]).getTime() / 1000),
            open: c[1], high: c[2], low: c[3], close: c[4], volume: c[5] ?? 0,
          })).sort((a, b) => a.time - b.time);
          dataRef.current = candles;
          renderAll();
          renderMarkers();
          chartRef.current?.timeScale().fitContent();
          setDataStamp(s => s + 1);
        })
        .catch((e) => {
          if (seq !== fetchSeq.current || e?.name === 'AbortError') return;
          setError(e.message || 'Failed to load chart data');
          dataRef.current = [];
          renderAll();
        })
        .finally(() => {
          if (seq === fetchSeq.current) setLoading(false);
        });
    }, SWITCH_DEBOUNCE_MS);

    return () => { clearTimeout(t); clearTimeout(retryTimerRef.current); ctrl.abort(); };
  }, [item, intervalKey, retryNonce, token, renderAll, renderMarkers]);

  // Clear pending auto-retry timer on unmount
  useEffect(() => () => clearTimeout(retryTimerRef.current), []);

  // Orders for markers
  useEffect(() => {
    let alive = true;
    if (!token) { setOrders([]); return; }
    getOrders(token)
      .then((data) => {
        if (!alive) return;
        const list = Array.isArray(data) ? data : (data.orders || data);
        setOrders(list || []);
      })
      .catch((e) => console.error('Failed to load orders for chart markers', e));
    return () => { alive = false; };
  }, [token]);

  // Refresh markers when orders change
  useEffect(() => { renderMarkers(); }, [orders, renderMarkers]);

  // Live order events → refresh markers
  useEffect(() => {
    const handler = () => {
      const t = localStorage.getItem('auth_token_v1');
      if (!t) return;
      getOrders(t).then((data) => {
        setOrders(Array.isArray(data) ? data : (data.orders || data || []));
      }).catch(() => {});
    };
    window.addEventListener('order_received', handler);
    return () => window.removeEventListener('order_received', handler);
  }, []);

  // ---- Toggles → full redraw ----
  useEffect(() => { renderAll(); }, [toggles, renderAll]);

  // ---- Live update forming candle from streaming LTP ----
  useEffect(() => {
    if (!item) return;
    const key = `${item.exch_seg || "NSE"}:${String(item.token)}`;
    const ltp = ltpMap[key]?.ltp;
    if (ltp == null) return;
    ltpRef.current = { key, ltp };

    const data = dataRef.current;
    if (!data.length) return;

    const period = PERIOD_SECONDS[intervalRef.current] || 900;
    const last = data[data.length - 1];
    const currentFrame = frameTime(new Date(), period);

    if (currentFrame === last.time) {
      last.high = Math.max(last.high, ltp);
      last.low = Math.min(last.low, ltp);
      last.close = ltp;
      renderLive();
    } else if (currentFrame > last.time) {
      data.push({ time: currentFrame, open: last.close, high: ltp, low: ltp, close: ltp, volume: 0 });
      if (data.length > MAX_CANDLES) data.splice(0, data.length - MAX_CANDLES);
      renderLive();
      renderMarkers();
    }
  }, [ltpMap, item, renderLive, renderMarkers]);

  // ---- Auto-append a new candle at interval boundaries even without ticks ----
  useEffect(() => {
    const id = setInterval(() => {
      const data = dataRef.current;
      const sel = itemRef.current;
      if (!sel || !data.length) return;
      const period = PERIOD_SECONDS[intervalRef.current] || 900;
      const last = data[data.length - 1];
      const currentFrame = frameTime(new Date(), period);
      if (currentFrame > last.time) {
        const ltp = ltpRef.current?.ltp ?? last.close;
        data.push({ time: currentFrame, open: last.close, high: Math.max(last.close, ltp), low: Math.min(last.close, ltp), close: ltp, volume: 0 });
        if (data.length > MAX_CANDLES) data.splice(0, data.length - MAX_CANDLES);
        renderLive();
      }
    }, 3000);
    return () => clearInterval(id);
  }, [renderLive]);

  // ---- Derived display values ----
  const ltpKey = item ? `${item.exch_seg || "NSE"}:${String(item.token)}` : null;
  const liveLtp = ltpKey ? ltpMap[ltpKey]?.ltp : null;
  const lastCandle = dataRef.current.length ? dataRef.current[dataRef.current.length - 1] : null;
  const shown = legendCandle ? legendCandle.candle : lastCandle;
  const shownPrevClose = legendCandle ? legendCandle.prevClose : (dataRef.current.length > 1 ? dataRef.current[dataRef.current.length - 2].close : null);

  // Previous day's close (last candle whose day is before today) for the daily % change
  const todayStart = new Date();
  todayStart.setHours(0, 0, 0, 0);
  let prevDayClose = null;
  for (let i = 0; i < dataRef.current.length; i++) {
    const cStart = new Date(dataRef.current[i].time * 1000);
    cStart.setHours(0, 0, 0, 0);
    if (cStart.getTime() < todayStart.getTime()) prevDayClose = dataRef.current[i].close;
  }

  const display = shown ? { open: shown.open, high: shown.high, low: shown.low, close: shown.close } : null;
  const shownPct = shown && shownPrevClose != null ? ((shown.close - shownPrevClose) / shownPrevClose) * 100 : null;
  const ltpDayPct = liveLtp != null && prevDayClose != null ? ((liveLtp - prevDayClose) / prevDayClose) * 100 : null;

  const symbol = item ? `${item.symbol} · ${item.exch_seg}:${item.token}` : "Select an instrument";

  const chgClass = (v) => v == null ? '' : (v >= 0 ? 'chg-up' : 'chg-down');
  const chgText = (v) => v == null ? '' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`;

  return (
    <div className="candle-chart">
      <div className="chart-toolbar">
        <span className="chart-title">{symbol}</span>
        <div className="chart-ind-toggles" title="Indicators">
          <label className="chart-ind-toggle">
            <input type="checkbox" checked={!!toggles.sma} onChange={(e) => setToggles(t => ({ ...t, sma: e.target.checked }))} />
            SMA
          </label>
          <label className="chart-ind-toggle">
            <input type="checkbox" checked={!!toggles.ema} onChange={(e) => setToggles(t => ({ ...t, ema: e.target.checked }))} />
            EMA
          </label>
          <label className="chart-ind-toggle">
            <input type="checkbox" checked={!!toggles.rsi} onChange={(e) => setToggles(t => ({ ...t, rsi: e.target.checked }))} />
            RSI
          </label>
          <label className="chart-ind-toggle">
            <input type="checkbox" checked={!!toggles.mom} onChange={(e) => setToggles(t => ({ ...t, mom: e.target.checked }))} />
            Mom
          </label>
          <label className="chart-ind-toggle">
            <input type="checkbox" checked={!!toggles.macd} onChange={(e) => setToggles(t => ({ ...t, macd: e.target.checked }))} />
            MACD
          </label>
        </div>
        <div className="chart-intervals">
          {INTERVALS.map(i => (
            <button
              key={i.key}
              className={`chart-interval-btn${i.key === intervalKey ? ' chart-interval-active' : ''}`}
              onClick={() => setIntervalKey(i.key)}
            >
              {i.label}
            </button>
          ))}
        </div>
      </div>

      {item && (
        <div className="chart-legend" data-v={dataStamp}>
          <span className="legend-ltp">
            LTP <b>{liveLtp != null ? liveLtp.toFixed(2) : '—'}</b>
            {ltpDayPct != null && <span className={chgClass(ltpDayPct)}> ({chgText(ltpDayPct)})</span>}
          </span>
          {display && (
            <>
              <span className="legend-item">O <b>{display.open.toFixed(2)}</b></span>
              <span className="legend-item">H <b style={{ color: UP }}>{display.high.toFixed(2)}</b></span>
              <span className="legend-item">L <b style={{ color: DOWN }}>{display.low.toFixed(2)}</b></span>
              <span className="legend-item">C <b>{display.close.toFixed(2)}</b></span>
              <span className={`legend-item ${chgClass(shownPct)}`}>{chgText(shownPct)}</span>
            </>
          )}
        </div>
      )}

      <div className="chart-body">
        <div ref={containerRef} className="chart-canvas" />
        {loading && <div className="chart-overlay chart-loading">Loading…</div>}
        {error && (
          <div className="chart-overlay chart-error">
            <span>{error}</span>
            <button className="chart-retry-btn" onClick={() => { setError(null); setRetryNonce(n => n + 1); }}>
              Retry
            </button>
          </div>
        )}
        {!item && <div className="chart-overlay chart-empty">Select an instrument from the watchlist</div>}
      </div>
    </div>
  );
}