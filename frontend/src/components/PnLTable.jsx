import React, { useState, useEffect } from 'react';
import { authFetch, BACKEND_BASE } from '../lib/AuthClient.js';
import './TableStyles.css';

export default function PnLTable() {
  const [pnlData, setPnlData] = useState({ records: [], summary: { total_profit: 0, total_loss: 0, net_pnl: 0 } });
  const [loading, setLoading] = useState(true);

  const fetchPnLData = async () => {
    try {
      const token = localStorage.getItem('auth_token_v1');
      const response = await authFetch(`${BACKEND_BASE}/portfolio/realized-pnl`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (!response.ok) throw new Error('Failed to fetch P&L data');
      const data = await response.json();
      setPnlData(data);
    } catch (error) {
      console.error('Error fetching P&L data:', error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPnLData();
    
    // Listen for portfolio updates
    const handlePortfolioUpdate = () => {
      fetchPnLData();
    };
    
    window.addEventListener('portfolio_update_received', handlePortfolioUpdate);
    return () => window.removeEventListener('portfolio_update_received', handlePortfolioUpdate);
  }, []);

  const formatNumber = (num) => parseFloat(num).toFixed(2);

  if (loading) return <div>Loading P&L data...</div>;

  return (
    <div className="pnl-table-container">
      <div className="pnl-summary" style={{ display: 'flex', gap: '20px', marginBottom: '15px', padding: '10px', background: '#f5f5f5', borderRadius: '5px' }}>
        <div style={{ color: '#28a745', fontWeight: 'bold' }}>
          Total Profit: ₹{formatNumber(pnlData.summary.total_profit)}
        </div>
        <div style={{ color: '#dc3545', fontWeight: 'bold' }}>
          Total Loss: ₹{formatNumber(pnlData.summary.total_loss)}
        </div>
        <div style={{ color: pnlData.summary.net_pnl >= 0 ? '#28a745' : '#dc3545', fontWeight: 'bold' }}>
          Net P&L: ₹{formatNumber(pnlData.summary.net_pnl)}
        </div>
        <button onClick={fetchPnLData} className="icon-btn" title="Refresh P&L data">↻</button>
      </div>
      
      <div style={{ maxHeight: '400px', overflowY: 'auto' }}>
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Symbol</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Exchange</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Product</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Qty</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Buy Avg</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Sell Avg</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Realized P&L</th>
              <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Date</th>
            </tr>
          </thead>
        <tbody>
          {pnlData.records.length === 0 ? (
            <tr>
              <td colSpan="8" style={{ textAlign: 'center', padding: '20px', color: '#666' }}>
                No realized P&L records found.
              </td>
            </tr>
          ) : (
            pnlData.records.map((record) => (
              <tr key={record.id}>
                <td>{record.symbol}</td>
                <td>{record.exchange}</td>
                <td>{record.product}</td>
                <td>{record.quantity}</td>
                <td>₹{formatNumber(record.buy_avg)}</td>
                <td>₹{formatNumber(record.sell_avg)}</td>
                <td style={{ color: record.realized_pnl >= 0 ? '#28a745' : '#dc3545', fontWeight: 'bold' }}>
                  ₹{formatNumber(record.realized_pnl)}
                </td>
                <td>{new Date(record.created_at).toLocaleString('en-IN', {
                  year: 'numeric',
                  month: '2-digit', 
                  day: '2-digit',
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit'
                })}</td>
              </tr>
            ))
          )}
          </tbody>
        </table>
      </div>
    </div>
  );
}