import React, { useState, useEffect, useCallback, useRef } from 'react';
import './TableStyles.css';
import { getNseMarketData, getNseHistory, placeOrder, postNseSnapshot, resolveNseInstrument } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';

const SLUGS = [
  { slug: '52week_high', label: '52-Week High' },
  { slug: '52week_low', label: '52-Week Low' },
  { slug: 'upper_band_hitters', label: 'Upper Band Hitters' },
  { slug: 'lower_band_hitters', label: 'Lower Band Hitters' },
  { slug: 'most_active', label: 'Most Active' },
  { slug: 'volume_gainers', label: 'Volume Gainers' },
  { slug: 'gainers', label: 'Top Gainers' },
  { slug: 'losers', label: 'Top Losers' },
];

const BAND_COLS = [
  { k: 'symbol', h: 'Symbol' },
  { k: 'series', h: 'Series' },
  { k: 'ltp', h: 'LTP', num: true },
  { k: 'change', h: 'Chg', num: true, sign: true },
  { k: 'pChange', h: '% Chg', num: true, sign: true, pct: true },
  { k: 'priceBand', h: 'Band %' },
  { k: 'highPrice', h: 'High', num: true },
  { k: 'lowPrice', h: 'Low', num: true },
  { k: 'yearHigh', h: 'Yr High', num: true },
  { k: 'yearLow', h: 'Yr Low', num: true },
  { k: 'totalTradedVol', h: 'Volume', num: true, compact: true },
  { k: 'turnover', h: 'Turnover (Cr)', num: true, crore: true },
];

const VARIATION_COLS = [
  { k: 'symbol', h: 'Symbol' },
  { k: 'series', h: 'Series' },
  { k: 'open_price', h: 'Open', num: true },
  { k: 'high_price', h: 'High', num: true },
  { k: 'low_price', h: 'Low', num: true },
  { k: 'ltp', h: 'LTP', num: true },
  { k: 'prev_price', h: 'Prev Close', num: true },
  { k: 'net_price', h: 'Net Chg', num: true, sign: true },
  { k: 'perChange', h: '% Chg', num: true, sign: true, pct: true },
  { k: 'trade_quantity', h: 'Qty', num: true, compact: true },
  { k: 'turnover', h: 'Turnover (Cr)', num: true, crore: true },
];

const COLS = {
  '52week_high': [
    { k: 'symbol', h: 'Symbol' },
    { k: 'comapnyName', h: 'Company' },
    { k: 'ltp', h: 'LTP', num: true },
    { k: 'pChange', h: '% Chg', num: true, sign: true, pct: true },
    { k: 'change', h: 'Chg', num: true, sign: true },
    { k: 'new52WHL', h: '52W High', num: true },
    { k: 'prev52WHL', h: 'Prev 52W High', num: true },
    { k: 'prevHLDate', h: '52W Date', align: 'left' },
    { k: 'series', h: 'Series' },
  ],
  '52week_low': [
    { k: 'symbol', h: 'Symbol' },
    { k: 'comapnyName', h: 'Company' },
    { k: 'ltp', h: 'LTP', num: true },
    { k: 'pChange', h: '% Chg', num: true, sign: true, pct: true },
    { k: 'change', h: 'Chg', num: true, sign: true },
    { k: 'new52WHL', h: '52W Low', num: true },
    { k: 'prev52WHL', h: 'Prev 52W Low', num: true },
    { k: 'prevHLDate', h: '52W Date', align: 'left' },
    { k: 'series', h: 'Series' },
  ],
  'upper_band_hitters': BAND_COLS,
  'lower_band_hitters': BAND_COLS,
  'most_active': [
    { k: 'symbol', h: 'Symbol' },
    { k: 'lastPrice', h: 'LTP', num: true },
    { k: 'pChange', h: '% Chg', num: true, sign: true, pct: true },
    { k: 'change', h: 'Chg', num: true, sign: true },
    { k: 'totalTradedVolume', h: 'Volume', num: true, compact: true },
    { k: 'totalTradedValue', h: 'Value (Cr)', num: true, crore: true },
    { k: 'open', h: 'Open', num: true },
    { k: 'previousClose', h: 'Prev Close', num: true },
    { k: 'yearHigh', h: 'Yr High', num: true },
    { k: 'yearLow', h: 'Yr Low', num: true },
  ],
  'volume_gainers': [
    { k: 'symbol', h: 'Symbol' },
    { k: 'companyName', h: 'Company' },
    { k: 'ltp', h: 'LTP', num: true },
    { k: 'pChange', h: '% Chg', num: true, sign: true, pct: true },
    { k: 'volume', h: 'Volume', num: true, compact: true },
    { k: 'week1AvgVolume', h: 'Wk1 Avg Vol', num: true, compact: true },
    { k: 'week1volChange', h: 'Wk1 Vol %', num: true, sign: true, pct: true },
    { k: 'turnover', h: 'Turnover (Cr)', num: true, crore: true },
  ],
  'gainers': VARIATION_COLS,
  'losers': VARIATION_COLS,
};

const VARIATION_INDEXES = [
  { value: 'NIFTY', label: 'NIFTY 50' },
  { value: 'BANKNIFTY', label: 'BANK NIFTY' },
  { value: 'NIFTYNEXT50', label: 'NIFTY NEXT 50' },
  { value: 'SecGtr20', label: '> Rs 20' },
  { value: 'SecLwr20', label: '< Rs 20' },
  { value: 'FOSec', label: 'F&O' },
  { value: 'allSec', label: 'All' },
];

function toNumber(v) {
  if (typeof v === 'number') return v;
  if (v === null || v === undefined || v === '') return NaN;
  const s = String(v).trim().replace(/,/g, '');
  const m = s.match(/^([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*(cr|l|k)?$/i);
  if (!m) return NaN;
  const mult = m[2] ? ({ cr: 1e7, l: 1e5, k: 1e3 })[m[2].toLowerCase()] : 1;
  return parseFloat(m[1]) * mult;
}

function fmtValue(v, col) {
  if (v === null || v === undefined || v === '') return '-';
  const n = toNumber(v);
  if (Number.isNaN(n)) return String(v);
  if (col.band) return `${n}`;
  let out;
  if (col.crore) {
    out = (n / 1e7) >= 100 ? (n / 1e7).toFixed(0) : (n / 1e7).toFixed(2);
  } else if (col.compact) {
    if (n >= 1e7) out = (n / 1e7).toFixed(1) + 'Cr';
    else if (n >= 1e5) out = (n / 1e5).toFixed(1) + 'L';
    else if (n >= 1e3) out = (n / 1e3).toFixed(1) + 'K';
    else out = n.toFixed(0);
  } else if (col.pct) {
    out = n.toFixed(2);
  } else {
    out = n % 1 === 0 ? n.toLocaleString() : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }
  return out;
}

function cellStyle(col, v) {
  const style = {};
  if (col.num || col.sign) style.textAlign = 'right';
  if (col.align) style.textAlign = col.align;
  if (col.sign) {
    const n = toNumber(v);
    if (!Number.isNaN(n) && n > 0) style.color = '#27ae60';
    if (!Number.isNaN(n) && n < 0) style.color = '#e74c3c';
  }
  return style;
}

export default function NseMarketData() {
  const [activeSlug, setActiveSlug] = useState(SLUGS[0].slug);
  const [live, setLive] = useState({ rows: [], fetched_at: null, as_of: null, market: null });
  const [history, setHistory] = useState([]); // [{ date, count, data }]
  const [viewDate, setViewDate] = useState(null); // null = live
  const [loading, setLoading] = useState(false);
  const [snapshotting, setSnapshotting] = useState(false);
  const [error, setError] = useState(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [trade, setTrade] = useState(null); // { instrument, side } compact quick-trade bar
  const [tradeError, setTradeError] = useState(null);
  const [tradeQty, setTradeQty] = useState('1');
  const [tradeOrderType, setTradeOrderType] = useState('MARKET');
  const [tradePrice, setTradePrice] = useState('');
  const [tradeBusy, setTradeBusy] = useState(false);
  const [tradeMsg, setTradeMsg] = useState(null); // { type, text }
  const refreshKey = useRef(0);

  const { addOne, selectOne } = useWatchlist();
  const token = localStorage.getItem('auth_token_v1');
  const isVariation = activeSlug === 'gainers' || activeSlug === 'losers';
  const [index, setIndex] = useState('NIFTY');

  const handleTrade = async (row) => {
    setTradeError(null);
    setTradeMsg(null);
    try {
      const res = await resolveNseInstrument(token, row.symbol);
      if (!res.instrument) {
        setTradeError(`"${row.symbol}" is not tradable via Angel (missing in instruments CSV)`);
        return;
      }
      const instrument = res.instrument;
      addOne(instrument);
      selectOne(instrument);
      setTrade({ instrument, side: 'BUY' });
      setTradeQty('1');
      setTradeOrderType('MARKET');
      setTradePrice(row.ltp ?? row.lastPrice ?? '');
    } catch (e) {
      setTradeError(e.message || 'Failed to resolve instrument');
    }
  };

  const handleQuickOrder = async (side) => {
    if (!trade) return;
    setTradeBusy(true);
    setTradeMsg(null);
    try {
      const qty = parseInt(tradeQty || '1', 10);
      if (!qty || qty <= 0) {
        setTradeMsg({ type: 'error', text: 'Enter a valid quantity' });
        return;
      }
      await placeOrder(localStorage.getItem('auth_token_v1'), {
        symboltoken: String(trade.instrument.token),
        tradingsymbol: trade.instrument.symbol,
        exchange: trade.instrument.exch_seg,
        producttype: 'DELIVERY',
        quantity: qty,
        price: tradeOrderType === 'MARKET' ? null : parseFloat(tradePrice),
        ordertype: tradeOrderType,
        transactiontype: side,
      });
      setTradeMsg({ type: 'success', text: `${trade.instrument.symbol} ${side} order placed` });
    } catch (e) {
      setTradeMsg({ type: 'error', text: e.message || String(e) });
    } finally {
      setTradeBusy(false);
    }
  };

  const load = useCallback(async (force = false) => {
    const key = ++refreshKey.current;
    setLoading(true);
    setError(null);
    try {
      const [liveData, histData] = await Promise.all([
        getNseMarketData(token, activeSlug, force, isVariation ? index : null),
        getNseHistory(token, activeSlug),
      ]);
      if (key !== refreshKey.current) return;
      setLive({ rows: liveData.rows || [], fetched_at: liveData.fetched_at, as_of: liveData.as_of, market: liveData.market });
      const hist = histData.days || [];
      setHistory(hist);
      if (viewDate && !hist.some(d => d.date === viewDate)) setViewDate(null);
    } catch (e) {
      if (key !== refreshKey.current) return;
      setError(e.message || 'Failed to load NSE data');
    } finally {
      if (key === refreshKey.current) setLoading(false);
    }
  }, [token, activeSlug, viewDate, isVariation, index]);

  useEffect(() => {
    setViewDate(null);
    setHistory([]);
    load(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeSlug, isVariation ? index : null]);

  useEffect(() => {
    if (!autoRefresh || viewDate) return;
    const id = setInterval(() => load(false), 60000);
    return () => clearInterval(id);
  }, [autoRefresh, viewDate, activeSlug, load]);

  const handleSnapshot = async () => {
    setSnapshotting(true);
    setError(null);
    try {
      await postNseSnapshot(token);
      await load(activeSlug);
    } catch (e) {
      setError(e.message || 'Snapshot failed');
    } finally {
      setSnapshotting(false);
    }
  };

  const cols = COLS[activeSlug] || [];
  const snapshot = history.find(d => d.date === viewDate);
  const rows = viewDate ? (snapshot ? snapshot.data : []) : (live.rows || []);
  const asOf = viewDate
    ? `Snapshot ${viewDate}`
    : (live.as_of
        ? `As of ${live.as_of} (NSE)` + (live.market ? ` · ${live.market}` : '')
        : (live.fetched_at ? `As of ${new Date(live.fetched_at).toLocaleString()}` : 'Loading...'));

  return (
    <div className="nse-market">
      <div className="nse-toolbar">
        <div className="nse-tabs">
          {SLUGS.map(({ slug, label }) => (
            <button
              key={slug}
              className={`btn btn-sm ${activeSlug === slug ? 'btn-primary' : 'btn-light'}`}
              onClick={() => setActiveSlug(slug)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {isVariation && (
        <div className="nse-toolbar nse-variation-bar">
          <span className="nse-asof">Index:</span>
          <div className="nse-tabs">
            {VARIATION_INDEXES.map(({ value, label }) => (
              <button
                key={value}
                className={`btn btn-sm ${index === value ? 'btn-primary' : 'btn-light'}`}
                onClick={() => setIndex(value)}
                disabled={viewDate !== null}
                title={viewDate !== null ? 'Switch back to Live to change index' : label}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="nse-subbar">
        <span className="nse-asof">{asOf}</span>
        <div className="nse-actions">
          <label className="nse-history">
            History:
            <select
              value={viewDate ?? ''}
              onChange={e => setViewDate(e.target.value || null)}
              style={{ marginLeft: 4 }}
            >
              <option value="">Live</option>
              {history.map(d => (
                <option key={d.date} value={d.date}>
                  {d.date} ({d.count})
                </option>
              ))}
            </select>
          </label>
          <label className="nse-autorefresh">
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={e => setAutoRefresh(e.target.checked)}
            />
            Auto (60s)
          </label>
          <button className="icon-btn" onClick={() => load(true)} disabled={loading} title="Refresh live data">
            {loading ? '⟳' : '↻'}
          </button>
          <button className="btn btn-sm secondary" onClick={handleSnapshot} disabled={snapshotting}>
            {snapshotting ? 'Saving…' : 'Store Snapshot'}
          </button>
        </div>
      </div>

      {error && <div className="nse-error">{error}</div>}
      {tradeError && <div className="nse-error">{tradeError}</div>}

      {trade && (
        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
          <div style={{ padding: '2px 6px', backgroundColor: '#34495e', borderRadius: '3px', display: 'flex', alignItems: 'center', gap: '4px', color: 'white', fontSize: '13px', flexWrap: 'wrap' }}>
            <strong style={{ color: trade?.side === 'SELL' ? '#dc3545' : '#27ae60' }}>{trade.instrument.symbol}</strong>
            <input
              type="text"
              placeholder="Qty"
              value={tradeQty}
              onChange={e => setTradeQty(e.target.value)}
              style={{ padding: '3px', width: '52px', fontSize: '12px' }}
            />
            <select value={tradeOrderType} onChange={e => setTradeOrderType(e.target.value)} style={{ padding: '3px', fontSize: '12px', width: '58px' }}>
              <option value="MARKET">MKT</option>
              <option value="LIMIT">LMT</option>
            </select>
            {tradeOrderType === 'LIMIT' && (
              <input
                type="text"
                placeholder="Price"
                value={tradePrice}
                onChange={e => setTradePrice(e.target.value)}
                style={{ padding: '3px', width: '60px', fontSize: '12px' }}
              />
            )}
            <button
              onClick={() => handleQuickOrder('BUY')}
              disabled={tradeBusy}
              style={{ padding: '3px 8px', backgroundColor: '#28a745', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px', cursor: 'pointer' }}
            >
              BUY
            </button>
            <button
              onClick={() => handleQuickOrder('SELL')}
              disabled={tradeBusy}
              style={{ padding: '3px 8px', backgroundColor: '#dc3545', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px', cursor: 'pointer' }}
            >
              SELL
            </button>
            <button
              onClick={() => { setTrade(null); setTradeMsg(null); }}
              style={{ padding: '3px 6px', backgroundColor: '#6c757d', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px', cursor: 'pointer' }}
            >
              ✕
            </button>
          </div>
          {tradeMsg && (
            <span style={{ color: tradeMsg.type === 'success' ? '#27ae60' : '#ff6b6b', fontSize: '12px' }}>{tradeMsg.text}</span>
          )}
        </div>
      )}

      <div className="nse-table-wrap">
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              {cols.map(c => (
                <th
                  key={c.k}
                  className="tbl-header"
                  style={{
                    backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10,
                    textAlign: c.num || c.sign ? 'right' : 'left',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {c.h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr><td colSpan={cols.length} style={{ textAlign: 'center', padding: '16px', color: 'var(--muted)' }}>
                {loading ? 'Loading…' : 'No data available'}
              </td></tr>
            )}
            {rows.map((row, i) => (
              <tr
                key={row.symbol ?? i}
                onClick={() => handleTrade(row)}
                style={{
                  cursor: 'pointer',
                  backgroundColor: trade?.instrument?.symbol === row.symbol
                    ? 'rgba(39,174,96,0.15)'
                    : (i % 2 === 0 ? 'rgba(255,255,255,0.02)' : 'transparent'),
                }}
                title={`Trade ${row.symbol}`}
              >
                {cols.map(c => (
                  <td key={c.k} style={cellStyle(c, row[c.k])}>
                    {fmtValue(row[c.k], c)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}