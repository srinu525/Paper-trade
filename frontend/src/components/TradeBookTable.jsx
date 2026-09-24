import React, { useState, useEffect } from 'react';
import './TableStyles.css';
import { getTrades } from '../lib/AuthClient.js';

export default function TradeBookTable() {
  const [trades, setTrades] = useState([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    let mounted = true;

    async function load() {
      try {
        setLoading(true);
        const token = localStorage.getItem('auth_token_v1');
        if (!token) return;
        const data = await getTrades(token);
        if (mounted) setTrades(data);
      } catch (e) {
        console.error('Failed to load trades', e);
      } finally { setLoading(false); }
    }
    load();

    // Listener for trade updates pushed from the server
    const tradeUpdateHandler = (ev) => {
      if (!mounted) return;
      const trade = ev.detail;
      setTrades(prev => [trade, ...prev]); // Add new trade to the top
    };

    window.addEventListener('trade_received', tradeUpdateHandler);

    return () => {
      mounted = false;
      window.removeEventListener('trade_received', tradeUpdateHandler);
    };
  }, []);

  return (
    <>
      {loading && <div>Loading trades...</div>}
      <div style={{ maxHeight: '400px', overflowY: 'auto' }}>
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Symbol</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Exchange</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Type</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Product</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Qnty</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Price</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Invested</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Date</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Time</th>
            </tr>
          </thead>
        <tbody>
          {trades.map((trade) => (
            <tr key={trade.id}>
              <td>{trade.symbol}</td>
              <td>{trade.exch_seg}</td>
              <td style={{ color: trade.side === 'BUY' ? '#28a745' : trade.side === 'SELL' ? '#dc3545' : 'inherit', fontWeight: 'bold' }}>{trade.side}</td>
              <td>{trade.product_type}</td>
              <td>{trade.quantity}</td>
              <td>{trade.price.toFixed(2)}</td>
              <td>{trade.invested.toFixed(2)}</td>
              <td>{trade.created_at ? new Date(trade.created_at + 'Z').toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata' }) : '-'}</td>
              <td>{trade.created_at ? new Date(trade.created_at + 'Z').toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata' }) : '-'}</td>
            </tr>
          ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
