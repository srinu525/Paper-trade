import React, { useState } from "react";
import { useFunds } from "../contexts/FundsContext.jsx";
import { useWatchlist } from "../contexts/WatchlistContext.jsx";
import { resetAllData } from "../lib/AuthClient.js";

const indexNumber = new Intl.NumberFormat('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export default function Navbar({ email, onLogout }) {
  const { fundsAvailable, investedAmount, totalPL, settledPL, currentValue, refreshFunds } = useFunds();
  const { ltpMap } = useWatchlist();
  const [resetting, setResetting] = useState(false);

  const renderIndex = (label, exchange, token) => {
    const quote = ltpMap[`${exchange}:${token}`];
    const price = Number(quote?.ltp);
    const previousClose = Number(quote?.previousClose);
    const hasPrice = Number.isFinite(price);
    const hasChange = hasPrice && Number.isFinite(previousClose) && previousClose > 0;
    const change = hasChange ? price - previousClose : null;
    const changePercent = hasChange ? (change / previousClose) * 100 : null;
    const tone = !hasChange || change === 0 ? 'neutral' : change > 0 ? 'positive' : 'negative';

    return (
      <div className="index-quote" key={label}>
        <span className="index-label">{label}</span>
        <strong>{hasPrice ? indexNumber.format(price) : '—'}</strong>
        <small className={`index-change ${tone}`}>
          {hasChange
            ? `${change > 0 ? '+' : change < 0 ? '−' : ''}${indexNumber.format(Math.abs(change))} (${changePercent > 0 ? '+' : changePercent < 0 ? '−' : ''}${Math.abs(changePercent).toFixed(2)}%)`
            : '—'}
        </small>
      </div>
    );
  };

  // Format numbers with Indian style commas (e.g., 10,00,000) and round to 2 decimal places
  const formatNumber = (num) => {
    const roundedNum = parseFloat(num).toFixed(2);
    const x = roundedNum.toString().split('.');
    let integerPart = x[0];
    const decimalPart = x.length > 1 ? '.' + x[1] : '';
    const lastThree = integerPart.substring(integerPart.length - 3);
    const otherNumbers = integerPart.substring(0, integerPart.length - 3);
    if(otherNumbers !== '') {
      const formattedOtherNumbers = otherNumbers.replace(/\B(?=(\d{2})+(?!\d))/g, ",");
      return formattedOtherNumbers + ',' + lastThree + decimalPart;
    } else {
      return lastThree + decimalPart;
    }
  };



  // Decide color for totalPL: green for positive or zero, red for negative
  const plColor = totalPL >= 0 ? 'lightgreen' : 'red';

  const handleReset = async () => {
    const confirmed = window.confirm('Are you sure you want to reset all trading data and funds? This action cannot be undone.');
    if (!confirmed) return;
    
    setResetting(true);
    try {
      const token = localStorage.getItem('auth_token_v1');
      await resetAllData(token);
      
      // Refresh funds and trigger page reload to clear all data
      await refreshFunds();
      window.location.reload();
    } catch (error) {
      console.error('Reset failed:', error);
      alert('Reset failed: ' + error.message);
    } finally {
      setResetting(false);
    }
  };

  return (
    <header className="navbar">
      <div className="brand">📈 Trading App</div>
      <div className="grow" />

      <div className="market-indices" aria-label="Live market indices">
        {renderIndex('NIFTY 50', 'NSE', '99926000')}
        {renderIndex('SENSEX', 'BSE', '99919000')}
      </div>

      <div className="funds" style={{ marginRight: 20, fontSize: '18px', display: 'flex', alignItems: 'center', gap: '12px', color: 'white' }}>
        <div>Funds: ₹{formatNumber(fundsAvailable)}</div>
        <div>Invested: ₹{formatNumber(investedAmount)}</div>
        <div>Current Value: ₹{formatNumber(currentValue)}</div>
        <div style={{ color: 'white' }}>P/L: <span style={{ color: plColor }}>₹{formatNumber(totalPL)}</span></div>
        <div style={{ color: 'white', fontSize: '18px' }}>
          Realized: <span style={{ color: settledPL >= 0 ? '#28a745' : '#dc3545' }}>₹{formatNumber(settledPL)}</span>
        </div>
        <button className="icon-btn" onClick={refreshFunds} title="Refresh funds">
          ↻
        </button>
        <button 
          className="btn danger" 
          onClick={handleReset} 
          disabled={resetting}
          title="Reset all data and funds"
          style={{ fontSize: '12px', padding: '4px 8px' }}
        >
          {resetting ? 'Resetting...' : 'Reset'}
        </button>
      </div>

      <div className="user">
        <span className="muted" style={{marginRight:8, fontSize:'14px'}}>{email}</span>
        {email && <button className="btn danger" onClick={onLogout}>Logout</button>}
      </div>
    </header>
  );
}
