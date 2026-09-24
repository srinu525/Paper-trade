import React, { useState, useEffect } from 'react';
import './TableStyles.css';
import { getPositions, placeOrder, getHoldings } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';

const API_BASE = import.meta.env.VITE_BACKEND_URL || 'http://localhost:8000';

export default function PositionsTable() {
  const { ltpMap, setPositionsTokens } = useWatchlist();
  const [positions, setPositions] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedRow, setSelectedRow] = useState(null);
  const [quantity, setQuantity] = useState('');
  const [price, setPrice] = useState('');
  const [orderType, setOrderType] = useState('MARKET');
  const [editingTarget, setEditingTarget] = useState(null);
  const [targetValue, setTargetValue] = useState('');
  const [editingStopLoss, setEditingStopLoss] = useState(null);
  const [stopLossValue, setStopLossValue] = useState('');
  const [editingField, setEditingField] = useState(null); // {index, field}
  const [editValue, setEditValue] = useState('');

  useEffect(() => {
    let mounted = true;

    async function load() {
      try {
        setLoading(true);
        const token = localStorage.getItem('auth_token_v1');
        if (!token) return;
        const data = await getPositions(token);
        const list = data.positions || [];
        if (mounted) setPositions(list);
      } catch (e) {
        console.error('Failed to load positions', e);
      } finally {
        setLoading(false);
      }
    }
    load();

    const handleTradeReceived = () => {
      load();
    };

    const handlePortfolioUpdate = () => {
      load();
    };

    window.addEventListener('trade_received', handleTradeReceived);
    window.addEventListener('portfolio_update_received', handlePortfolioUpdate);

    return () => {
      mounted = false;
      window.removeEventListener('trade_received', handleTradeReceived);
      window.removeEventListener('portfolio_update_received', handlePortfolioUpdate);
    };
  }, []);

  // Set positions tokens for LTP subscription
  useEffect(() => {
    setPositionsTokens(positions.map(p => ({ token: p.instrument_token, exch_seg: p.exch_seg })));
  }, [setPositionsTokens, positions]);

  const handleRowClick = (position, index) => {
    setSelectedRow(index);
    const ltpKey = `${position.exch_seg}:${String(position.instrument_token)}`;
    const liveLtp = ltpMap[ltpKey]?.ltp || position.ltp || 0;
    setPrice(liveLtp.toString());
    
    // Set quantity based on position type
    const posQty = Math.abs(position.quantity);
    
    // For NFO, convert to lots
    if (position.exch_seg === 'NFO' && position.lotsize) {
      const lots = posQty / position.lotsize;
      setQuantity(String(lots));
    } else {
      setQuantity(String(posQty));
    }
  };

  const handlePlaceOrder = async (side) => {
    if (selectedRow === null || !quantity) return;
    const position = positions[selectedRow];
    
    // Debug: Log the trailing status
    console.log(`[Order] Position: ${position.symbol}, Side: ${side}, is_trailing_active:`, position.is_trailing_active, typeof position.is_trailing_active);
    
    // Check if trying to BUY when trailing is active (check for truthy value, 1, or true)
    if (side === 'BUY' && (position.is_trailing_active === 1 || position.is_trailing_active === true)) {
      alert(`Cannot add to position with active trailing stop-loss.\n\nPosition: ${position.symbol}\nTrailing SL is active.\n\nPlease close the position first or wait for trailing SL to trigger.`);
      return;
    }
    
    try {
      // If this is a delivery sell, validate holdings on the client before placing the order
      const actualQuantity = parseInt(quantity);
      const isDelivery = position.product !== 'INTRADAY';
      if (side === 'SELL' && isDelivery) {
        const token = localStorage.getItem('auth_token_v1');
        const holdingsData = await getHoldings(token);
        const holding = holdingsData.holdings.find(h => String(h.symboltoken) === String(position.instrument_token) && h.exchange === position.exch_seg);
        const availableQuantity = holding?.quantity || 0;
        if (availableQuantity < actualQuantity) {
          alert(`Insufficient holdings. Available: ${availableQuantity}, Required: ${actualQuantity}`);
          return;
        }
      }
      const token = localStorage.getItem('auth_token_v1');
      await placeOrder(token, {
        symboltoken: position.instrument_token,
        tradingsymbol: position.symbol,
        exchange: position.exch_seg,
        instrumenttype: position.instrumenttype,
        producttype: position.product,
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

  const handleTargetClick = (position, index, e) => {
    e.stopPropagation();
    if (position.product !== 'INTRADAY') return; // Only allow editing for INTRADAY
    setEditingTarget(index);
    setTargetValue((position.target ?? 3).toString());
  };

  const handleTargetUpdate = async (position, index) => {
    try {
      const token = localStorage.getItem('auth_token_v1');
      const response = await fetch(`${API_BASE}/positions/target`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          position_id: position.id,
          target: parseFloat(targetValue)
        })
      });
      if (response.ok) {
        const updatedPositions = [...positions];
        updatedPositions[index].target = parseFloat(targetValue);
        setPositions(updatedPositions);
      } else {
        console.error('Failed to update target:', await response.text());
      }
    } catch (error) {
      console.error('Failed to update target:', error);
    }
    setEditingTarget(null);
  };

  const handleStopLossClick = (position, index, e) => {
    e.stopPropagation();
    if (position.product !== 'INTRADAY') return; // Only allow editing for INTRADAY
    setEditingStopLoss(index);
    setStopLossValue((position.stop_loss ?? 2).toString());
  };

  const handleStopLossUpdate = async (position, index) => {
    try {
      const token = localStorage.getItem('auth_token_v1');
      const response = await fetch(`${API_BASE}/positions/stop_loss`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          position_id: position.id,
          stop_loss: parseFloat(stopLossValue)
        })
      });
      if (response.ok) {
        const updatedPositions = [...positions];
        updatedPositions[index].stop_loss = parseFloat(stopLossValue);
        setPositions(updatedPositions);
      } else {
        console.error('Failed to update stop loss:', await response.text());
      }
    } catch (error) {
      console.error('Failed to update stop loss:', error);
    }
    setEditingStopLoss(null);
  };

  const handleFieldClick = (position, index, field, e) => {
    e.stopPropagation();
    setEditingField({ index, field });
    setEditValue((position[field] ?? '').toString());
  };

  const handleFieldUpdate = async (position, index, field) => {
    try {
      const token = localStorage.getItem('auth_token_v1');
      const value = editValue === '' ? null : parseFloat(editValue);
      const response = await fetch(`${API_BASE}/positions/trailing`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          position_id: position.id,
          [field]: value
        })
      });
      if (response.ok) {
        const updatedPositions = [...positions];
        updatedPositions[index][field] = value;
        setPositions(updatedPositions);
      } else {
        console.error(`Failed to update ${field}:`, await response.text());
      }
    } catch (error) {
      console.error(`Failed to update ${field}:`, error);
    }
    setEditingField(null);
  };

  const handleSettlePositions = async () => {
    if (!confirm('Settle all DELIVERY positions to holdings?')) return;
    try {
      const token = localStorage.getItem('auth_token_v1');
      const response = await fetch(`${API_BASE}/settlement/settle-positions`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`
        }
      });
      if (response.ok) {
        const result = await response.json();
        alert(result.message);
      } else {
        const error = await response.json();
        alert('Settlement failed: ' + (error.detail || 'Unknown error'));
      }
    } catch (error) {
      console.error('Settlement failed:', error);
      alert('Settlement failed: ' + error.message);
    }
  };

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '5px' }}>
        <button 
          onClick={handleSettlePositions}
          style={{ 
            padding: '4px 10px', 
            backgroundColor: '#3498db', 
            color: 'white', 
            border: 'none', 
            borderRadius: '3px', 
            fontSize: '12px',
            cursor: 'pointer'
          }}
          title="Settle all DELIVERY positions to holdings"
        >
          Settle Positions
        </button>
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
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Product</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Side</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Quantity</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>Avg Price</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>LTP</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }}>P/L</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Activation Point">AP</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Stop Loss Price">SL</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Break Even Price">BE</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Trailing Jump">TJ</th>
            <th style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10, padding: '8px' }} title="Trailing Active">Trail</th>
          </tr>
        </thead>
      <tbody>
        {positions.map((position, index) => {
          const ltpKey = `${position.exch_seg}:${String(position.instrument_token)}`;
          const liveLtp = ltpMap[ltpKey]?.ltp || position.ltp || 0;
          const pnl = liveLtp ? ((liveLtp - position.avgPrice) * position.quantity).toFixed(2) : "-";
          const side = position.quantity > 0 ? 'BUY' : 'SELL';
          const displayQuantity = Math.abs(position.quantity);
          
          const renderEditableField = (field, value) => {
            const isEditing = editingField?.index === index && editingField?.field === field;
            
            // Calculate absolute price for display
            let calculatedPrice = null;
            if (value !== null && value !== undefined && position.avgPrice) {
              const isLong = position.quantity > 0;
              if (field === 'activation_point') {
                // AP: Long = entry + AP, Short = entry - AP
                calculatedPrice = isLong ? position.avgPrice + value : position.avgPrice - value;
              } else if (field === 'stop_loss_points') {
                // SL: Long = entry - SL, Short = entry + SL
                calculatedPrice = isLong ? position.avgPrice - value : position.avgPrice + value;
              } else if (field === 'break_even_points') {
                // BE: Long = entry + BE, Short = entry - BE
                calculatedPrice = isLong ? position.avgPrice + value : position.avgPrice - value;
              }
            }
            
            return (
              <td onClick={(e) => handleFieldClick(position, index, field, e)} style={{ cursor: 'pointer' }}>
                {isEditing ? (
                  <input
                    type="text"
                    value={editValue}
                    onChange={(e) => setEditValue(e.target.value)}
                    onBlur={() => handleFieldUpdate(position, index, field)}
                    onKeyPress={(e) => e.key === 'Enter' && handleFieldUpdate(position, index, field)}
                    onClick={(e) => e.stopPropagation()}
                    autoFocus
                    style={{ width: '60px', padding: '2px' }}
                  />
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                    <span>{value !== null && value !== undefined ? parseFloat(value).toFixed(2) : '-'}</span>
                    {calculatedPrice !== null && (
                      <span style={{ fontSize: '10px', color: '#95a5a6', marginTop: '2px' }}>
                        ({calculatedPrice.toFixed(2)})
                      </span>
                    )}
                  </div>
                )}
              </td>
            );
          };
          
          return (
            <tr key={index} onClick={() => handleRowClick(position, index)} style={{ cursor: 'pointer', backgroundColor: selectedRow === index ? '#2c3e50' : 'transparent', color: selectedRow === index ? 'white' : 'inherit' }}>
              <td>{position.symbol}</td>
              <td>{position.exch_seg}</td>
              <td>{position.product}</td>
              <td style={{ color: side === 'BUY' ? '#28a745' : side === 'SELL' ? '#dc3545' : 'inherit', fontWeight: 'bold' }}>{side}</td>
              <td>{displayQuantity}</td>
              <td>{position.avgPrice.toFixed(2)}</td>
              <td>{liveLtp ? liveLtp.toFixed(2) : "-"}</td>
              <td style={{ color: pnl !== "-" && parseFloat(pnl) >= 0 ? '#28a745' : '#dc3545', fontWeight: 'bold' }}>{pnl}</td>
              {renderEditableField('activation_point', position.activation_point)}
              {renderEditableField('stop_loss_points', position.stop_loss_points)}
              {renderEditableField('break_even_points', position.break_even_points)}
              {renderEditableField('trailing_jump', position.trailing_jump)}
              <td style={{ color: position.is_trailing_active ? '#28a745' : '#6c757d' }}>
                {position.is_trailing_active && position.stop_loss_points !== null && position.stop_loss_points !== undefined ? (
                  <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                    <span>{parseFloat(position.stop_loss_points).toFixed(2)}</span>
                    <span style={{ fontSize: '10px', color: '#95a5a6', marginTop: '2px' }}>
                      ({(position.quantity > 0 
                        ? position.avgPrice - position.stop_loss_points 
                        : position.avgPrice + position.stop_loss_points
                      ).toFixed(2)})
                    </span>
                  </div>
                ) : '-'}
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
