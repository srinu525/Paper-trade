import React, { useState } from "react";
import { useFunds } from "../contexts/FundsContext.jsx";
import { resetAllData } from "../lib/AuthClient.js";

const DEFAULT_FUNDS = 1000000;

export default function Navbar({ email, onLogout }) {
  const { fundsAvailable, investedAmount, totalPL, settledPL, currentValue, refreshFunds } = useFunds();
  const [resetting, setResetting] = useState(false);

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
