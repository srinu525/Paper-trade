import React, { useState, useEffect } from 'react';
import { useWatchlist, MAX_WATCHLIST } from '../contexts/WatchlistContext.jsx';
import { BACKEND_BASE, refreshAngelSession } from '../lib/AuthClient.js';

export default function Watchlist({ disabled }) {
  const { items, item: selected, selectOne, removeOne, msg, ltpMap, forceSendSet } = useWatchlist();
  const [refreshing, setRefreshing] = useState(false);

  const handleRefreshAll = async () => {
    setRefreshing(true);
    try {
      const token = localStorage.getItem('auth_token_v1');
      
      // 1. Refresh Angel One session
      try {
        await refreshAngelSession(token);
      } catch (error) {
        console.error('Session refresh failed:', error);
      }
      
      // 2. Reconnect stream
      try {
        const response = await fetch(`${BACKEND_BASE}/reconnect-stream`, {
          method: 'POST',
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (!response.ok) throw new Error('Stream reconnect failed');
      } catch (error) {
        console.error('Stream reconnect failed:', error);
      }
      
    } catch (error) {
      console.error('Refresh failed:', error);
    } finally {
      setRefreshing(false);
    }
  };

  // Ensure websocket subscription when items change
  useEffect(() => {
    if (items.length > 0) {
      try { forceSendSet(); } catch (e) { /* ignore */ }
    }
  }, [items]);

  if (items.length === 0) {
    return (
      <div className="watchlist-empty">
        <p>Your watchlist is empty.</p>
        <p>Use the search panel to find and add a symbol.</p>
      </div>
    );
  }

  const selectedKey = selected ? `${selected.exch_seg}:${String(selected.token)}` : null;

  return (
    <div className="watchlist">
      {msg && <div className="watchlist-msg">{msg}</div>}
      <ul className="watchlist-list">
        {items.map(it => {
          const ltpKey = `${it.exch_seg}:${String(it.token)}`;
          const ltpData = ltpMap[ltpKey];
          const livePrice = Number(ltpData?.ltp);
          const previousClose = Number(ltpData?.previousClose);
          const hasDayChange = Number.isFinite(livePrice) && Number.isFinite(previousClose) && previousClose > 0;
          const dayChange = hasDayChange ? livePrice - previousClose : null;
          const dayChangePercent = hasDayChange ? (dayChange / previousClose) * 100 : null;
          const dayChangeTone = !hasDayChange || dayChange === 0 ? 'neutral' : dayChange > 0 ? 'positive' : 'negative';
          const active = selectedKey === ltpKey;
          return (
            <li
              key={ltpKey}
              className={`watchlist-item${active ? ' watchlist-item-active' : ''}`}
              onClick={() => selectOne(it)}
              title={active ? "Selected for trading" : "Click to select for trading"}
            >
              <div className="item-top">
                <span className="item-symbol">
                  {(() => {
                    const sym = String(it.symbol || '');
                    const m = sym.match(/^(.*?)(\d+(?:\.\d+)?)(CE|PE)$/);
                    if (!m) return sym;
                    return <>{m[1]}{m[2]} <span style={{ color: m[3] === 'CE' ? '#22c55e' : '#ef4444', fontWeight: 700 }}>{m[3]}</span></>;
                  })()}
                </span>
                <button
                  className="btn-remove icon-btn"
                  onClick={(e) => { e.stopPropagation(); removeOne(it); }}
                  title={disabled ? "Cannot remove in algo mode" : "Remove from watchlist"}
                  disabled={disabled}
                >
                  &times;
                </button>
              </div>
              <span className="item-token">{it.exch_seg} · Token {it.token}</span>
              <span className="item-ltp">
                {Number.isFinite(livePrice) ? livePrice.toFixed(2) : "—"}
              </span>
              <span className={`item-day-change ${dayChangeTone}`} title="Change from previous close">
                {hasDayChange
                  ? `${dayChange > 0 ? '+' : dayChange < 0 ? '−' : ''}₹${Math.abs(dayChange).toFixed(2)} (${dayChangePercent > 0 ? '+' : dayChangePercent < 0 ? '−' : ''}${Math.abs(dayChangePercent).toFixed(2)}%)`
                  : '—'}
              </span>
            </li>
          );
        })}
      </ul>
      <div className="wl-footer">
        <span className="wl-count">{items.length}/{MAX_WATCHLIST} instruments</span>
        <button
          className="icon-btn"
          onClick={handleRefreshAll}
          disabled={refreshing}
          title="Refresh session and stream"
        >
          {refreshing ? '⟳' : '🔄'}
        </button>
      </div>
    </div>
  );
}
