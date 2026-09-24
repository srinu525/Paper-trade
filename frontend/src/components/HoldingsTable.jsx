import React, { useState, useEffect } from 'react';
import './TableStyles.css';
import { getHoldings, placeOrder } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';

const API_BASE = import.meta.env.VITE_BACKEND_URL || 'http://localhost:5000';

export default function HoldingsTable() {
  const { ltpMap, setHoldingsTokens } = useWatchlist();
  const [holdings, setHoldings] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedRow, setSelectedRow] = useState(null);
  const [quantity, setQuantity] = useState('');
  const [price, setPrice] = useState('');
  const [orderType, setOrderType] = useState('MARKET');
  const [editingField, setEditingField] = useState(null); // {index, field}
  const [editValue, setEditValue] = useState('');

  useEffect(() => {
    let mounted = true;

    async function load() {
      try {
        setLoading(true);
        const token = localStorage.getItem('auth_token_v1');
        if (!token) return;
        const data = await getHoldings(token);
        const list = data.holdings || [];
        if (mounted) setHoldings(list);
      } catch (e) {
        console.error('Failed to load holdings', e);
      } finally {
        setLoading(false);
      }
    }
    load();
    
    // Listen for portfolio updates
    const handlePortfolioUpdate = () => {
      if (mounted) load();
    };
    
    window.addEventListener('portfolio_update_received', handlePortfolioUpdate);
    return () => { 
      mounted = false;
      window.removeEventListener('portfolio_update_received', handlePortfolioUpdate);
    };
  }, []);

  // Set holdings tokens for LTP subscription
  useEffect(() => {
    setHoldingsTokens(holdings.map(h => ({ token: h.instrument_token, exch_seg: h.exch_seg })));
  }, [setHoldingsTokens, holdings]);

  const handleRowClick = (holding, index) => {
    setSelectedRow(index);
    const ltpKey = `${holding.exch_seg}:${String(holding.instrument_token)}`;
    const liveLtp = ltpMap[ltpKey]?.ltp || holding.current_value / holding.quantity;
    setPrice(liveLtp.toString());
    
    // Set quantity based on holding
    const holdingQty = holding.quantity;
    
    // For NFO, convert to lots
    if (holding.exch_seg === 'NFO' && holding.lotsize) {
      const lots = holdingQty / holding.lotsize;
      setQuantity(String(lots));
    } else {
      setQuantity(String(holdingQty));
    }
  };

  const handlePlaceOrder = async (side) => {
    if (selectedRow === null || !quantity) return;
    const holding = holdings[selectedRow];
    
    // Check if trying to BUY when trailing is active (check for truthy value, 1, or true)
    if (side === 'BUY' && (holding.is_trailing_active === 1 || holding.is_trailing_active === true)) {
      alert(`Cannot add to holding with active trailing stop-loss.\n\nHolding: ${holding.symbol}\nTrailing SL is active.\n\nPlease close the holding first or wait for trailing SL to trigger.`);
      return;
    }
    
    try {
      const token = localStorage.getItem('auth_token_v1');
      await placeOrder(token, {
        symboltoken: holding.instrument_token,
        tradingsymbol: holding.symbol,
        exchange: holding.exch_seg,
        instrumenttype: holding.instrumenttype || '',
        producttype: 'CNC',
        quantity: parseInt(quantity),
        price: orderType === 'MARKET' ? null : parseFloat(price),
        ordertype: orderType,
        transactiontype: side
      });
      setQuantity('');
      setPrice('');
      setSelectedRow(null);
    } catch (error) {
      console.error('Order placement failed:', error);
      alert('Order placement failed: ' + error.message);
    }
  };

  const handleFieldEdit = (index, field) => {
    const holding = holdings[index];
    setEditingField({ index, field });
    setEditValue(holding[field] !== null && holding[field] !== undefined ? String(holding[field]) : '');
  };

  const handleFieldSave = async () => {
    if (!editingField) return;
    const { index, field } = editingField;
    const holding = holdings[index];
    
    try {
      const token = localStorage.getItem('auth_token_v1');
      const value = editValue === '' ? null : parseFloat(editValue);
      const response = await fetch(`${API_BASE}/holdings/${holding.id}/trailing`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          [field]: value
        })
      });

      if (!response.ok) {
        throw new Error('Failed to update trailing parameter');
      }

      // Reload holdings to get updated values
      const data = await getHoldings(token);
      setHoldings(data.holdings || []);
      
      setEditingField(null);
      setEditValue('');
    } catch (error) {
      console.error('Failed to update trailing parameter:', error);
      alert('Failed to update: ' + error.message);
    }
  };

  const handleFieldCancel = () => {
    setEditingField(null);
    setEditValue('');
  };

  const renderEditableField = (field, value, holdingIndex) => {
    const isEditing = editingField && editingField.field === field && editingField.index === holdingIndex;
    
    if (isEditing) {
      return (
        <td onClick={(e) => e.stopPropagation()}>
          <input
            type="text"
            value={editValue}
            onChange={(e) => setEditValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleFieldSave();
              if (e.key === 'Escape') handleFieldCancel();
            }}
            onBlur={handleFieldSave}
            autoFocus
            style={{ width: '60px', padding: '2px', fontSize: '12px' }}
          />
        </td>
      );
    }

    // Calculate price for display
    let calculatedPrice = null;
    const holding = holdings[holdingIndex];
    if (holding && value !== null && value !== undefined && holding.avg_price) {
      // Holdings are always long positions
      if (field === 'activation_point') {
        // AP: entry + AP
        calculatedPrice = holding.avg_price + value;
      } else if (field === 'stop_loss_points') {
        // SL: entry - SL
        calculatedPrice = holding.avg_price - value;
      } else if (field === 'break_even_points') {
        // BE: entry + BE
        calculatedPrice = holding.avg_price + value;
      }
    }

    return (
      <td 
        onClick={(e) => {
          e.stopPropagation();
          handleFieldEdit(holdingIndex, field);
        }}
        style={{ cursor: 'pointer', position: 'relative' }}
        title="Click to edit"
      >
        {value !== null && value !== undefined ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
            <span>{parseFloat(value).toFixed(2)}</span>
            {calculatedPrice !== null && (
              <span style={{ fontSize: '10px', color: '#95a5a6', marginTop: '2px' }}>
                ({calculatedPrice.toFixed(2)})
              </span>
            )}
          </div>
        ) : (
          <span style={{ color: '#95a5a6' }}>-</span>
        )}
      </td>
    );
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <div style={{ flex: 1 }}></div>
        {selectedRow !== null && (
          <div style={{ padding: '2px 6px', backgroundColor: '#34495e', marginBottom: '2px', borderRadius: '3px', display: 'flex', alignItems: 'center', gap: '4px', color: 'white', fontSize: '13px' }}>
            <input
              type="text"
              placeholder="Qty"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              style={{ padding: '3px', width: '62px', fontSize: '12px' }}
            />
            <select value={orderType} onChange={(e) => setOrderType(e.target.value)} style={{ padding: '3px', fontSize: '12px', width: '50px' }}>
              <option value="MARKET">MKT</option>
              <option value="LIMIT">LMT</option>
            </select>
            {orderType === 'LIMIT' && (
              <input
                type="text"
                placeholder="Price"
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                style={{ padding: '3px', width: '77px', fontSize: '12px' }}
              />
            )}
            <button onClick={() => handlePlaceOrder('BUY')} style={{ padding: '3px 8px', backgroundColor: '#28a745', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px' }}>BUY</button>
            <button onClick={() => handlePlaceOrder('SELL')} style={{ padding: '3px 8px', backgroundColor: '#dc3545', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px' }}>SELL</button>
            <button onClick={() => setSelectedRow(null)} style={{ padding: '3px 6px', backgroundColor: '#6c757d', color: 'white', border: 'none', borderRadius: '2px', fontSize: '12px' }}>✕</button>
          </div>
        )}
      </div>
      <div style={{ maxHeight: '400px', overflowY: 'auto', clear: 'both' }}>
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Symbol</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Exchange</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Quantity</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Avg Price</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>LTP</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>P&L</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Activation Point">AP</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Stop Loss Points">SL</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Break Even Points">BE</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Trailing Jump">TJ</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Trailing Active">Trail</th>
          </tr>
        </thead>
      <tbody>
        {holdings.map((holding, index) => {
          const ltpKey = `${holding.exch_seg}:${String(holding.instrument_token)}`;
          const liveLtp = ltpMap[ltpKey]?.ltp || holding.current_value / holding.quantity;
          const currentValue = liveLtp * holding.quantity;
          const pnl = currentValue - holding.invested;
          return (
            <tr key={holding.id} onClick={() => handleRowClick(holding, index)} style={{ cursor: 'pointer', backgroundColor: selectedRow === index ? '#2c3e50' : 'transparent', color: selectedRow === index ? 'white' : 'inherit' }}>
              <td>{holding.symbol}</td>
              <td>{holding.exch_seg}</td>
              <td>{holding.quantity}</td>
              <td>{holding.avg_price.toFixed(2)}</td>
              <td>{liveLtp.toFixed(2)}</td>
              <td style={{ color: pnl >= 0 ? '#28a745' : '#dc3545', fontWeight: 'bold' }}>{pnl.toFixed(2)}</td>
              {renderEditableField('activation_point', holding.activation_point, index)}
              {renderEditableField('stop_loss_points', holding.stop_loss_points, index)}
              {renderEditableField('break_even_points', holding.break_even_points, index)}
              {renderEditableField('trailing_jump', holding.trailing_jump, index)}
              <td style={{ color: holding.is_trailing_active ? '#28a745' : '#6c757d' }}>
                {holding.is_trailing_active && holding.stop_loss_points !== null && holding.stop_loss_points !== undefined ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                    <span>{parseFloat(holding.stop_loss_points).toFixed(2)}</span>
                    <span style={{ fontSize: '10px', color: '#95a5a6', marginTop: '2px' }}>
                      ({(holding.avg_price - holding.stop_loss_points).toFixed(2)})
                    </span>
                  </div>
                ) : (
                  <span style={{ color: '#6c757d' }}>-</span>
                )}
              </td>
            </tr>
          );
        })}
        </tbody>
      </table>
      </div>
    </div>
  );
}
