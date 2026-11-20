import React, { useState, useEffect, useCallback, useRef } from 'react';
import './TableStyles.css';
import { getScannerResults, runScanner, placeOrder } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';

const COLS = [
  { k: 'symbol', h: 'Symbol', bold: true },
  { k: 'name', h: 'Company' },
  { k: 'last_price', h: 'LTP', num: true },
  { k: 'change_pct', h: '% Chg', num: true, sign: true, pct: true },
  { k: 'high_252', h: '52W High', num: true },
  { k: 'pct_off_high', h: '% of 52W High', num: true, offHigh: true },
  { k: 'rsi14', h: 'RSI(14)', num: true },
  { k: 'rs_nifty_3m', h: 'RS 3M', num: true, rs: true },
  { k: 'rs_nifty_6m', h: 'RS 6M', num: true, rs: true },
  { k: 'avg_value_cr', h: 'Value (Cr)', num: true, valueCr: true },
  { k: 'vol_ratio', h: 'Vol xAvg', num: true, vol: true },
  { k: 'score', h: 'Score', num: true, score: true },
  { k: 'passes_all', h: 'Pass', pass: true },
];

function fmtValue(v, col) {
  if (v === null || v === undefined || v === '') return '-';
  const n = parseFloat(v);
  if (Number.isNaN(n)) return String(v);
  if (col.offHigh) return (n * 100).toFixed(1) + '%';
  if (col.valueCr) return n.toLocaleString(undefined, { maximumFractionDigits: 1 });
  if (col.rs) return n.toFixed(2);
  if (col.pct || col.score) return n.toFixed(0);
  if (col.num) return n % 1 === 0 ? n.toLocaleString() : n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  return String(v);
}

function cellStyle(col, r) {
  const style = {};
  if (col.num || col.sign) style.textAlign = 'right';
  if (col.bold) style.fontWeight = 'bold';
  if (col.sign) {
    const n = parseFloat(r[col.k]);
    if (!Number.isNaN(n) && n > 0) style.color = '#27ae60';
    if (!Number.isNaN(n) && n < 0) style.color = '#e74c3c';
  }
  if (col.rs) {
    const n = parseFloat(r[col.k]);
    if (!Number.isNaN(n)) style.color = n > 1 ? '#27ae60' : (n < 0.95 ? '#e74c3c' : 'inherit');
    style.fontWeight = 'bold';
  }
  if (col.vol) {
    const n = parseFloat(r[col.k]);
    if (!Number.isNaN(n)) style.color = n >= 1.5 ? '#27ae60' : 'inherit';
  }
  if (col.score) {
    const n = parseFloat(r[col.k]);
    if (n >= 80) style.color = '#27ae60';
    else if (n >= 60) style.color = '#7fbf7f';
    else if (n >= 40) style.color = '#f0ad4e';
    style.fontWeight = 'bold';
  }
  return style;
}

function scoreTag(score) {
  if (score >= 80) return { label: 'HIGH', color: '#27ae60' };
  if (score >= 60) return { label: 'GOOD', color: '#7fbf7f' };
  if (score >= 40) return { label: 'FAIR', color: '#f0ad4e' };
  return { label: 'WEAK', color: '#6c757d' };
}

function signalHints(r) {
  const parts = [];
  if (r.signals?.ema_trend) parts.push('EMA20>50>200');
  if (r.signals?.near_high) parts.push('near 52W high');
  if (r.signals?.higher_highs) parts.push('higher highs');
  if (r.signals?.rsi_ok) parts.push('RSI in range');
  if (r.signals?.rs_ok) parts.push('beats market');
  if (r.signals?.volume_ok) parts.push('volume bump');
  return parts;
}

export default function ScannerResults() {
  const [state, setState] = useState({
    results: [], tradeDate: null, fetchedAt: null, loading: false, running: false, error: null, lastRun: null,
  });
  const [passesOnly, setPassesOnly] = useState(false);
  const [trade, setTrade] = useState(null);
  const [tradeMsg, setTradeMsg] = useState(null);
  const [tradeBusy, setTradeBusy] = useState(false);
  const [tradeQty, setTradeQty] = useState('1');
  const [tradeOrderType, setTradeOrderType] = useState('MARKET');
  const [tradePrice, setTradePrice] = useState('');
  const refreshKey = useRef(0);

  const { addOne, selectOne } = useWatchlist();
  const token = localStorage.getItem('auth_token_v1');

  const load = useCallback(async () => {
    const key = ++refreshKey.current;
    setState(s => ({ ...s, loading: true, error: null }));
    try {
      const data = await getScannerResults(token, { limit: 500, passesOnly });
      if (key !== refreshKey.current) return;
      setState(s => ({
        ...s, results: data.results || [], tradeDate: data.trade_date, fetchedAt: data.created_at, loading: false,
      }));
    } catch (e) {
      if (key !== refreshKey.current) return;
      setState(s => ({ ...s, loading: false, error: e.message || 'Failed to load scan results' }));
    }
  }, [token, passesOnly]);

  useEffect(() => { load(); }, [load]);

  const handleRun = async () => {
    setState(s => ({ ...s, running: true, error: null }));
    try {
      const res = await runScanner(token);
      setState(s => ({ ...s, running: false, lastRun: res }));
      await load();
    } catch (e) {
      setState(s => ({ ...s, running: false, error: e.message || 'Scanner run failed' }));
    }
  };

  const handleTrade = (row) => {
    const instrument = {
      token: String(row.token),
      symbol: row.symbol,
      name: row.name || row.symbol,
      exch_seg: 'NSE',
      instrumenttype: 'EQ',
    };
    addOne(instrument);
    selectOne(instrument);
    setTrade({ instrument, side: 'BUY' });
    setTradeQty('1');
    setTradeOrderType('MARKET');
    setTradePrice(row.last_price ?? '');
    setTradeMsg(null);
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

  const asOf = state.tradeDate
    ? `Scan ${state.tradeDate}` + (state.fetchedAt ? ` · ${new Date(state.fetchedAt).toLocaleString()}` : '')
    : 'No scan stored yet';

  return (
    <div className="nse-market">
      <div className="nse-subbar">
        <span className="nse-asof">{state.running ? 'Scanning…' : asOf}</span>
        {state.lastRun && (
          <span className="nse-asof" style={{ marginLeft: 8 }}>
            last run: universe {state.lastRun.universe} · seeded {state.lastRun.updated?.toLocaleString?.() ?? state.lastRun.updated} rows
            {state.lastRun.ingested_days != null && ` · ${state.lastRun.ingested_days} days`} · candidates {state.lastRun.candidates}
          </span>
        )}
        <div className="nse-actions">
          <label className="nse-autorefresh" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
            <input
              type="checkbox"
              checked={passesOnly}
              onChange={e => setPassesOnly(e.target.checked)}
            />
            Only full passes
          </label>
          <button className="icon-btn" onClick={load} disabled={state.loading} title="Refresh results">
            {state.loading ? '⟳' : '↻'}
          </button>
          <button className="btn btn-sm secondary" onClick={handleRun} disabled={state.running}>
            {state.running ? 'Running…' : 'Run Scan'}
          </button>
        </div>
      </div>

      {state.error && <div className="nse-error">{state.error}</div>}
      {tradeMsg && (
        <div>
          <span style={{ color: tradeMsg.type === 'success' ? '#27ae60' : '#ff6b6b', fontSize: '12px' }}>{tradeMsg.text}</span>
        </div>
      )}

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
        </div>
      )}

      <div className="nse-table-wrap">
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              {COLS.map(c => (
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
            {state.results.length === 0 && (
              <tr><td colSpan={COLS.length} style={{ textAlign: 'center', padding: '16px', color: 'var(--muted)' }}>
                {state.loading ? 'Loading…' : (state.error ? 'Error loading results' : 'No results. Click "Run Scan" to scan for strong uptrends.')}
              </td></tr>
            )}
            {state.results.map((row, i) => {
              const tag = scoreTag(row.score);
              return (
                <tr
                  key={row.token ?? i}
                  onClick={() => handleTrade(row)}
                  style={{
                    cursor: 'pointer',
                    backgroundColor: trade?.instrument?.symbol === row.symbol
                      ? 'rgba(39,174,96,0.15)'
                      : (i % 2 === 0 ? 'rgba(255,255,255,0.02)' : 'transparent'),
                  }}
                  title={`${row.symbol} · ${signalHints(row).join(', ') || 'no signals'}`}
                >
                  {COLS.map(c => {
                    if (c.pass) {
                      return (
                        <td key={c.k} style={{ textAlign: 'center' }}>
                          {row.passes_all
                            ? <span style={{ display: 'inline-block', padding: '1px 6px', borderRadius: '3px', backgroundColor: '#27ae60', color: 'white', fontSize: '11px', fontWeight: 'bold' }}>✓</span>
                            : <span style={{ display: 'inline-block', padding: '1px 6px', borderRadius: '3px', backgroundColor: 'rgba(255,255,255,0.08)', color: '#6c757d', fontSize: '11px' }}>—</span>}
                        </td>
                      );
                    }
                    if (c.score) {
                      return (
                        <td key={c.k}>
                          <span style={{ fontWeight: 'bold', color: tag.color }}>{row.score}</span>
                          <span style={{ marginLeft: 6, fontSize: '10px', color: '#6c757d' }}>{tag.label}</span>
                        </td>
                      );
                    }
                    return (
                      <td key={c.k} style={cellStyle(c, row)}>
                        {fmtValue(row[c.k], c)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}