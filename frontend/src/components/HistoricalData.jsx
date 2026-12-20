import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  createChart,
} from 'lightweight-charts';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';
import { getDailyHistory } from '../lib/AuthClient.js';

const RANGES = [
  { label: '1M', days: 30 },
  { label: '3M', days: 90 },
  { label: '6M', days: 180 },
  { label: '1Y', days: 365 },
];

const CACHE_TTL_MS = 5 * 60 * 1000;
const candleCache = new Map();

function parseCandles(rows) {
  const out = [];
  const seen = new Set();
  for (const row of rows || []) {
    if (!Array.isArray(row) || row.length < 6) continue;
    const time = String(row[0] || '').slice(0, 10);
    const open = Number(row[1]);
    const high = Number(row[2]);
    const low = Number(row[3]);
    const close = Number(row[4]);
    const volume = Number(row[5]) || 0;
    if (!time || seen.has(time)) continue;
    if (![open, high, low, close].every(Number.isFinite)) continue;
    seen.add(time);
    out.push({ time, open, high, low, close, volume });
  }
  out.sort((a, b) => a.time.localeCompare(b.time));
  return out;
}

function fmtPrice(v) {
  return Number.isFinite(v)
    ? v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—';
}

function fmtSigned(v) {
  if (!Number.isFinite(v)) return '—';
  const sign = v > 0 ? '+' : v < 0 ? '−' : '';
  return `${sign}${Math.abs(v).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtVolume(v) {
  if (!Number.isFinite(v)) return '—';
  if (v >= 1e7) return `${(v / 1e7).toFixed(2)}Cr`;
  if (v >= 1e5) return `${(v / 1e5).toFixed(2)}L`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)}K`;
  return v.toFixed(0);
}

function fmtPct(v) {
  if (!Number.isFinite(v)) return '—';
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(2)}%`;
}

const toneClass = (v) => (v > 0 ? 'up' : v < 0 ? 'down' : '');

export default function HistoricalData() {
  const { item: selected } = useWatchlist();
  const token = localStorage.getItem('auth_token_v1');

  const [days, setDays] = useState(90);
  const [candles, setCandles] = useState([]);
  const [source, setSource] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [reload, setReload] = useState(0);

  const containerRef = useRef(null);
  const chartRef = useRef(null);
  const candleSeriesRef = useRef(null);
  const volumeSeriesRef = useRef(null);

  const selectedKey = selected ? `${selected.exch_seg || 'NSE'}:${selected.token}` : '';
  const cacheKey = selectedKey ? `${selectedKey}:${days}` : '';

  useEffect(() => {
    if (!containerRef.current) return undefined;
    const chart = createChart(containerRef.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: 'transparent' },
        textColor: '#8493a8',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: 'rgba(132,153,177,.07)' },
        horzLines: { color: 'rgba(132,153,177,.07)' },
      },
      rightPriceScale: { borderColor: 'rgba(132,153,177,.2)' },
      timeScale: { borderColor: 'rgba(132,153,177,.2)', rightOffset: 3, barSpacing: 8 },
      crosshair: { mode: CrosshairMode.Normal },
    });
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: '#35c995',
      downColor: '#f07178',
      wickUpColor: '#35c995',
      wickDownColor: '#f07178',
      borderVisible: false,
    });
    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volumeSeriesRef.current = volumeSeries;

    return () => {
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!selected || !token) {
      setCandles([]);
      setSource(null);
      setError(null);
      setLoading(false);
      return undefined;
    }

    const cached = candleCache.get(cacheKey);
    if (cached && Date.now() - cached.at < CACHE_TTL_MS) {
      setCandles(cached.candles);
      setSource(cached.source);
      setError(null);
      setLoading(false);
      return undefined;
    }

    let cancelled = false;
    const exch = selected.exch_seg || 'NSE';

    setCandles([]);
    setSource(null);
    setError(null);
    setLoading(true);

    (async () => {
      try {
        const res = await getDailyHistory(token, {
          exchange: exch,
          symboltoken: String(selected.token),
          days,
        });
        const parsed = parseCandles(res.candles);
        candleCache.set(cacheKey, { at: Date.now(), candles: parsed, source: res.source || null });
        if (!cancelled) {
          setCandles(parsed);
          setSource(res.source || null);
        }
      } catch (e) {
        if (!cancelled) {
          setCandles([]);
          setSource(null);
          setError(e.message || 'Failed to load historical data');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => { cancelled = true; };
  }, [cacheKey, days, reload, selected, token]);

  useEffect(() => {
    const chart = chartRef.current;
    const candleSeries = candleSeriesRef.current;
    const volumeSeries = volumeSeriesRef.current;
    if (!chart || !candleSeries || !volumeSeries) return;

    candleSeries.setData(candles.map((c) => ({
      time: c.time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    })));
    volumeSeries.setData(candles.map((c) => ({
      time: c.time,
      value: c.volume,
      color: c.close >= c.open ? 'rgba(53,201,149,.45)' : 'rgba(240,113,120,.45)',
    })));
    if (candles.length) chart.timeScale().fitContent();
  }, [candles]);

  const summary = useMemo(() => {
    if (!candles.length) return null;
    const first = candles[0];
    const last = candles[candles.length - 1];
    const prev = candles.length > 1 ? candles[candles.length - 2] : null;
    return {
      last,
      dayPct: prev && prev.close ? ((last.close - prev.close) / prev.close) * 100 : null,
      periodPct: first.close ? ((last.close - first.close) / first.close) * 100 : null,
      high: Math.max(...candles.map((c) => c.high)),
      low: Math.min(...candles.map((c) => c.low)),
      count: candles.length,
    };
  }, [candles]);

  const rows = useMemo(() => candles.map((c, i) => {
    const prevClose = i > 0 ? candles[i - 1].close : null;
    const gap = prevClose != null ? c.open - prevClose : null;
    const lowRange = c.open - c.low;
    const highRange = c.high - c.open;
    const change = c.close - c.open;
    const pct = c.open ? (change / c.open) * 100 : null;
    return { ...c, gap, lowRange, highRange, change, pct };
  }), [candles]);

  const analysis = useMemo(() => {
    if (!rows.length) return null;
    const lows = rows.map((r) => r.lowRange);
    const highs = rows.map((r) => r.highRange);
    const changes = rows.map((r) => r.change);
    const pcts = rows.map((r) => r.pct).filter(Number.isFinite);
    const gaps = rows.map((r) => r.gap).filter(Number.isFinite);
    const max = (values) => (values.length ? Math.max(...values) : null);
    const min = (values) => (values.length ? Math.min(...values) : null);
    const avg = (values) => (values.length
      ? values.reduce((sum, value) => sum + value, 0) / values.length
      : null);
    return {
      count: rows.length,
      maxLow: max(lows),
      avgLow: avg(lows),
      maxHigh: max(highs),
      avgHigh: avg(highs),
      maxChange: max(changes),
      minChange: min(changes),
      avgChange: avg(changes),
      maxPct: max(pcts),
      minPct: min(pcts),
      avgPct: avg(pcts),
      maxGap: max(gaps),
      minGap: min(gaps),
    };
  }, [rows]);

  const tableRows = useMemo(() => rows.slice().reverse(), [rows]);

  const handleRefresh = () => {
    if (cacheKey) candleCache.delete(cacheKey);
    setReload((r) => r + 1);
  };

  const displaySymbol = selected?.symbol || 'Select an instrument';

  return (
    <section className="hist-panel">
      <div className="hist-head">
        <div className="hist-title">
          <span className="eyebrow">HISTORICAL</span>
          <h3>{displaySymbol}</h3>
          {selected && (
            <span className="hist-sub">
              {selected.exch_seg || 'NSE'} · Token {selected.token} · Daily candles
            </span>
          )}
        </div>
        <div className="hist-controls">
          <div className="hist-ranges">
            {RANGES.map((r) => (
              <button
                key={r.label}
                type="button"
                className={days === r.days ? 'active' : ''}
                onClick={() => setDays(r.days)}
              >
                {r.label}
              </button>
            ))}
          </div>
          <button
            type="button"
            className="btn btn-light hist-refresh"
            onClick={handleRefresh}
            disabled={!selected || loading}
            title="Refresh historical data"
          >
            ⟳
          </button>
        </div>
      </div>

      {summary && (
        <div className="hist-summary">
          <span className="hist-chip">Close <b>{fmtPrice(summary.last.close)}</b></span>
          <span className={`hist-chip ${toneClass(summary.dayPct)}`}>
            Day <b>{fmtPct(summary.dayPct)}</b>
          </span>
          <span className={`hist-chip ${toneClass(summary.periodPct)}`}>
            {RANGES.find((r) => r.days === days)?.label || ''} return <b>{fmtPct(summary.periodPct)}</b>
          </span>
          <span className="hist-chip">High <b>{fmtPrice(summary.high)}</b></span>
          <span className="hist-chip">Low <b>{fmtPrice(summary.low)}</b></span>
          <span className="hist-chip">Bars <b>{summary.count}</b></span>
          {source && (
            <span
              className="hist-chip"
              title={source === 'bhavcopy'
                ? 'Served from the local NSE bhavcopy store — no broker API calls'
                : 'Fetched from the Angel One historical API'}
            >
              Source <b>{source === 'bhavcopy' ? 'NSE bhavcopy' : 'Angel One'}</b>
            </span>
          )}
        </div>
      )}

      <div className="hist-chart-wrap">
        <div ref={containerRef} className="hist-chart" />
        {!selected && (
          <div className="hist-overlay">Select a watchlist instrument to view its daily candles.</div>
        )}
        {selected && loading && <div className="hist-overlay">Loading daily candles…</div>}
        {selected && !loading && error && <div className="hist-overlay hist-error">{error}</div>}
        {selected && !loading && !error && !candles.length && (
          <div className="hist-overlay">No historical data returned for this instrument.</div>
        )}
      </div>

      {analysis && (
        <div className="hist-analysis">
          <div className="hist-analysis-head">
            <span className="eyebrow">ANALYSIS</span>
            <span className="hist-analysis-sub">
              Computed from all {analysis.count} sessions in the table below · mirrors the Dream Project Analysis sheet
            </span>
          </div>
          <div className="hist-metrics">
            <div className="hist-metric" title="Max of (Open − Low)">
              <span>Max Low</span>
              <b>{fmtPrice(analysis.maxLow)}</b>
            </div>
            <div className={`hist-metric hist-metric-pair ${toneClass(analysis.minChange)}`} title="Min of (Close - Open) and (Close - Open) / Open">
              <span>Min Change / %</span>
              <b className="hist-metric-pair-val">
                <span>{fmtSigned(analysis.minChange)}</span>
                <span className="hist-pair-sep">/</span>
                <span className={toneClass(analysis.minPct)}>{fmtPct(analysis.minPct)}</span>
              </b>
            </div>
            <div className="hist-metric" title="Max of (High − Open)">
              <span>Max High</span>
              <b>{fmtPrice(analysis.maxHigh)}</b>
            </div>
            <div className={`hist-metric hist-metric-pair ${toneClass(analysis.maxChange)}`} title="Max of (Close - Open) and (Close - Open) / Open">
              <span>Max Change / %</span>
              <b className="hist-metric-pair-val">
                <span>{fmtSigned(analysis.maxChange)}</span>
                <span className="hist-pair-sep">/</span>
                <span className={toneClass(analysis.maxPct)}>{fmtPct(analysis.maxPct)}</span>
              </b>
            </div>
            <div className="hist-metric" title="Average of (Open − Low)">
              <span>Avg Low</span>
              <b>{fmtPrice(analysis.avgLow)}</b>
            </div>
            <div className="hist-metric" title="Average of (High − Open)">
              <span>Avg High</span>
              <b>{fmtPrice(analysis.avgHigh)}</b>
            </div>
            <div className={`hist-metric ${toneClass(analysis.avgChange)}`} title="Average of (Close − Open)">
              <span>Avg Change</span>
              <b>{fmtSigned(analysis.avgChange)}</b>
            </div>
            <div className={`hist-metric ${toneClass(analysis.avgPct)}`} title="Average of (Close − Open) / Open">
              <span>Avg % Change</span>
              <b>{fmtPct(analysis.avgPct)}</b>
            </div>
            <div className={`hist-metric ${toneClass(analysis.maxGap)}`} title="Max of (Open − Previous close)">
              <span>Max Gap</span>
              <b>{fmtSigned(analysis.maxGap)}</b>
            </div>
            <div className={`hist-metric ${toneClass(analysis.minGap)}`} title="Min of (Open − Previous close)">
              <span>Min Gap</span>
              <b>{fmtSigned(analysis.minGap)}</b>
            </div>
          </div>
        </div>
      )}

      {tableRows.length > 0 && (
        <div className="hist-table-wrap">
          <table className="hist-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Open</th>
                <th>High</th>
                <th>Low</th>
                <th>Close</th>
                <th title="Open − Previous close">Gap</th>
                <th title="Open − Low">LOW</th>
                <th title="High − Open">HIGH</th>
                <th title="Close − Open">Change</th>
                <th title="(Close − Open) / Open">% Chg</th>
                <th>Volume</th>
              </tr>
            </thead>
            <tbody>
              {tableRows.map((r) => (
                <tr key={r.time}>
                  <td>{r.time}</td>
                  <td>{fmtPrice(r.open)}</td>
                  <td>{fmtPrice(r.high)}</td>
                  <td>{fmtPrice(r.low)}</td>
                  <td>{fmtPrice(r.close)}</td>
                  <td className={toneClass(r.gap)}>{fmtSigned(r.gap)}</td>
                  <td>{fmtPrice(r.lowRange)}</td>
                  <td>{fmtPrice(r.highRange)}</td>
                  <td className={toneClass(r.change)}>{fmtSigned(r.change)}</td>
                  <td className={toneClass(r.pct)}>{fmtPct(r.pct)}</td>
                  <td>{fmtVolume(r.volume)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
