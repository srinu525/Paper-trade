import React, { useState, useRef, useEffect } from 'react';
import './TableStyles.css';
import { updateOrder } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';
import { useOrders } from '../hooks/useOrders.js';

export default function OrdersTable() {
  const { ltpMap, setOrdersTokens } = useWatchlist();
  const { orders, loading, refreshOrders } = useOrders();
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [actionLoading, setActionLoading] = useState(false);
  const [editingOrderId, setEditingOrderId] = useState(null);
  const [inlineEditPrice, setInlineEditPrice] = useState('');
  const [inlineEditQuantity, setInlineEditQuantity] = useState('');
  const [errorMessage, setErrorMessage] = useState(null);
  const [successMessage, setSuccessMessage] = useState(null);

  const containerRef = useRef(null);

  // Set orders tokens for LTP subscription
  useEffect(() => {
    setOrdersTokens(orders.map(o => ({ token: o.instrument_token, exch_seg: o.exch_seg })));
  }, [orders, setOrdersTokens]);

  // Handle outside clicks
  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (editingOrderId !== null) return;
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        if (selectedOrder) setSelectedOrder(null);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [selectedOrder, editingOrderId]);

  const canModifyCancel = selectedOrder && selectedOrder.status?.toLowerCase() === 'pending' && !actionLoading;

  const handleCancel = async () => {
    if (!selectedOrder) return;
    
    const confirmed = window.confirm(`Are you sure you want to cancel order ${selectedOrder.oid} for ${selectedOrder.symbol}?`);
    if (!confirmed) return;
    
    setActionLoading(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    
    try {
      const token = localStorage.getItem('auth_token_v1');
      await updateOrder(token, selectedOrder.oid, { status: 'canceled' });
      setSuccessMessage('Order canceled successfully.');
      refreshOrders();
    } catch (e) {
      console.error('Failed to cancel order', e);
      setErrorMessage('Failed to cancel order');
    } finally {
      setActionLoading(false);
    }
  };

  const startInlineEdit = (order) => {
    setEditingOrderId(order.oid);
    setInlineEditPrice(order.price ?? '');
    setInlineEditQuantity(order.quantity ?? '');
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  const saveInlineEdit = async (oid) => {
    setActionLoading(true);
    setErrorMessage(null);
    setSuccessMessage(null);
    
    try {
      const token = localStorage.getItem('auth_token_v1');
      const body = {
        price: inlineEditPrice !== '' ? parseFloat(inlineEditPrice) : undefined,
        quantity: inlineEditQuantity !== '' ? parseInt(inlineEditQuantity, 10) : undefined,
      };
      await updateOrder(token, oid, body);
      setSuccessMessage('Order modified successfully.');
      setEditingOrderId(null);
      refreshOrders();
    } catch (e) {
      console.error('Failed to modify order', e);
      setErrorMessage('Failed to modify order');
    } finally {
      setActionLoading(false);
    }
  };

  const cancelInlineEdit = () => {
    setEditingOrderId(null);
    setErrorMessage(null);
    setSuccessMessage(null);
  };

  return (
    <div ref={containerRef}>
      {errorMessage && <div style={{ color: 'red', marginBottom: 8 }}>{errorMessage}</div>}
      {successMessage && <div style={{ color: 'green', marginBottom: 8 }}>{successMessage}</div>}
      
      <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8, justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {canModifyCancel && (
            <>
              <button
                className="icon-btn danger"
                onClick={handleCancel}
                disabled={actionLoading}
                title={actionLoading ? 'Cancelling...' : 'Cancel Order'}
              >
                {actionLoading ? '⟳' : '✖'}
              </button>
              <button
                className="icon-btn"
                onClick={() => startInlineEdit(selectedOrder)}
                disabled={actionLoading}
                title="Edit Order"
              >
                ✏
              </button>
            </>
          )}
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {editingOrderId !== null && (
            <>
              <button
                className="icon-btn"
                onClick={() => saveInlineEdit(editingOrderId)}
                disabled={actionLoading}
                title={actionLoading ? 'Saving...' : 'Save'}
              >
                ✔
              </button>
              <button
                className="icon-btn danger"
                onClick={cancelInlineEdit}
                disabled={actionLoading}
                title="Cancel Edit"
              >
                &times;
              </button>
            </>
          )}
          <button 
            className="icon-btn" 
            onClick={refreshOrders} 
            disabled={loading} 
            title={loading ? 'Refreshing...' : 'Refresh'}
          >
            {loading ? '⟳' : '↻'}
          </button>
        </div>
      </div>
      
      <div style={{ maxHeight: '400px', overflowY: 'auto' }}>
        <table className="tbl" style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Symbol</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Exchange</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Order Type</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Product</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Side</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Quantity</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Price</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>LTP</th>
              <th className="tbl-header" style={{ backgroundColor: '#2c3e50', color: 'white', position: 'sticky', top: 0, zIndex: 10 }}>Status</th>
            </tr>
          </thead>
          <tbody>
            {orders.map((order, index) => (
              <tr
                key={order.oid ?? index}
                onClick={() => {
                  if (order.status?.toLowerCase() === 'pending' && editingOrderId === null) {
                    setSelectedOrder(order);
                    setErrorMessage(null);
                    setSuccessMessage(null);
                  }
                }}
                style={{
                  cursor: order.status?.toLowerCase() === 'pending' ? 'pointer' : 'default',
                  backgroundColor: selectedOrder?.oid === order.oid ? '#2c3e50' : 'transparent',
                  color: selectedOrder?.oid === order.oid ? 'white' : 'inherit',
                }}
              >
                <td>{order.symbol}</td>
                <td>{order.exch_seg}</td>
                <td>{order.order_type ?? order.instrumenttype ?? '-'}</td>
                <td>{order.product_type}</td>
                <td style={{ color: order.side === 'BUY' ? '#28a745' : order.side === 'SELL' ? '#dc3545' : 'inherit', fontWeight: 'bold' }}>{order.side}</td>
                <td>
                  {editingOrderId === order.oid ? (
                    <input
                      type="number"
                      value={inlineEditQuantity}
                      onChange={e => setInlineEditQuantity(e.target.value)}
                      disabled={actionLoading}
                      style={{ width: '100px' }}
                      min="0"
                    />
                  ) : (
                    order.quantity
                  )}
                </td>
                <td>
                  {editingOrderId === order.oid ? (
                    <input
                      type="number"
                      value={inlineEditPrice}
                      onChange={e => setInlineEditPrice(e.target.value)}
                      disabled={actionLoading}
                      style={{ width: '100px' }}
                      min="0"
                    />
                  ) : (
                    order.price ? order.price.toFixed(2) : '-'
                  )}
                </td>
                <td>
                  {(() => {
                    const ltpKey = `${order.exch_seg}:${String(order.instrument_token)}`;
                    const ltpValue = ltpMap[ltpKey]?.ltp || order.ltp;
                    const canExecute = order.side === 'BUY' ? ltpValue > order.price : ltpValue < order.price;
                    return (
                      <span>
                        {ltpValue ? ltpValue.toFixed(2) : '-'}
                      </span>
                    );
                  })()}
                </td>
                <td>{order.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}