import React, { useState, useEffect } from 'react';
import { placeOrder, getPreferences, putPreferences, searchSymbols, getHoldings, getPositions, getTradingMode, putTradingMode } from '../lib/AuthClient.js';
import { useWatchlist } from '../contexts/WatchlistContext.jsx';
import { useFunds } from '../contexts/FundsContext.jsx';

export default function OrderForm({ item: propItem, onClose, initialSide }) {
  const { item: ctxItem, ltpMap } = useWatchlist();
  const { fundsAvailable, updateFunds, refreshFunds } = useFunds();
  const item = propItem || ctxItem; // prefer prop, fallback to watchlist context

  const [transactionType, setTransactionType] = useState('BUY');
  const [orderType, setOrderType] = useState('MARKET');
  const [productType, setProductType] = useState('INTRADAY');
  const [price, setPrice] = useState('');
  const [quantity, setQuantity] = useState('1');
  const [lots, setLots] = useState('1');
  const [loaded, setLoaded] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);
  const [success, setSuccess] = useState(null);
  const [lotSize, setLotSize] = useState(null);
  const [algoMode, setAlgoMode] = useState(false);
  
  // Trailing stop-loss fields
  const [activationPoint, setActivationPoint] = useState('');
  const [stopLossPrice, setStopLossPrice] = useState('');
  const [breakEvenPrice, setBreakEvenPrice] = useState('');
  const [trailingJump, setTrailingJump] = useState('');

  const lastTokenRef = React.useRef();

  // Listen for position selection events
  useEffect(() => {
    const handlePositionSelected = (event) => {
      const { quantity: posQty, exch_seg, product } = event.detail;
      if (exch_seg === 'NFO') {
        const lotsize = item?.lotsize || lotSize || 1;
        setLots(String(Math.ceil(posQty / lotsize)));
      } else {
        setQuantity(String(posQty));
      }
    };
    window.addEventListener('position_selected', handlePositionSelected);
    return () => window.removeEventListener('position_selected', handlePositionSelected);
  }, [item, lotSize]);

  useEffect(() => {
    // Reset messages when item changes
    setError(null);
    setSuccess(null);

    // Only reset form values when switching between different symbols (not on initial load or page refresh)
    // Keep trailing parameters persistent across symbol changes
    if (loaded && lastTokenRef.current && lastTokenRef.current !== item?.token) {
      setTransactionType('BUY');
      setOrderType('MARKET');
      setProductType('INTRADAY');
      setPrice('');
      setQuantity(1);
      setLots(1);
      // Don't reset trailing parameters - they should persist across symbols
      // setActivationPoint('');
      // setStopLossPrice('');
      // setBreakEvenPrice('');
      // setTrailingJump('');
    }

    lastTokenRef.current = item?.token;
  }, [item, loaded]);

  // Fetch lot size for NFO items if not present
  useEffect(() => {
    if (item?.exch_seg === 'NFO' && !item.lotsize) {
      const fetchLotSize = async () => {
        try {
          const res = await searchSymbols(item.symbol, 'derivative', 'NFO', 1, false);
          const found = res.items.find(i => i.token === item.token);
          if (found) {
            setLotSize(found.lotsize);
          }
        } catch (e) {
          console.warn('Failed to fetch lot size', e);
        }
      };
      fetchLotSize();
    } else {
      setLotSize(null);
    }
  }, [item]);

  // Load persisted form values on mount
  useEffect(() => {
    const loadPreferences = async () => {
      const token = localStorage.getItem('auth_token_v1');
      const keys = ['transactionType', 'orderType', 'productType', 'price', 'quantity', 'lots', 'algoMode', 'activationPoint', 'stopLossPrice', 'breakEvenPrice', 'trailingJump'];
      const prefKeys = keys.map(k => `orderForm_${k}`);
      let backendPrefs = {};
      if (token) {
        try {
          const res = await getPreferences(token);
          backendPrefs = res.preferences || {};
        } catch (e) {
          console.warn('Failed to load preferences:', e);
        }
        try {
          const modeRes = await getTradingMode(token);
          setAlgoMode(modeRes.trading_mode === 'algo');
        } catch (e) {
          console.warn('Failed to load trading mode:', e);
        }
      }
      const values = prefKeys.map(key => backendPrefs[key] ?? localStorage.getItem(key));
      setTransactionType(values[0] || 'BUY');
      setOrderType(values[1] || 'MARKET');
      setProductType(values[2] || 'DELIVERY');
      setPrice(values[3] || '');
      setQuantity(values[4] ? String(parseInt(values[4], 10) || 1) : '1');
      setLots(values[5] ? String(parseInt(values[5], 10) || 1) : '1');
      // algoMode is set from trading mode above
      setActivationPoint(values[7] || '');
      setStopLossPrice(values[8] || '');
      setBreakEvenPrice(values[9] || '');
      setTrailingJump(values[10] || '');
      setLoaded(true);
    };
    loadPreferences();
  }, []);

  // Prefill BUY/SELL from quick-trade panels (after persisted prefs have loaded)
  useEffect(() => {
    if (loaded && initialSide && (initialSide === 'BUY' || initialSide === 'SELL')) {
      setTransactionType(initialSide);
    }
  }, [loaded, initialSide]);

  // Persist form values to backend and localStorage
  useEffect(() => {
    if (loaded) {
      const savePreferences = async () => {
        const token = localStorage.getItem('auth_token_v1');
        const prefs = {
          orderForm_transactionType: transactionType,
          orderForm_orderType: orderType,
          orderForm_productType: productType,
          orderForm_price: price,
          orderForm_algoMode: algoMode ? '1' : '0',
          orderForm_activationPoint: activationPoint,
          orderForm_stopLossPrice: stopLossPrice,
          orderForm_breakEvenPrice: breakEvenPrice,
          orderForm_trailingJump: trailingJump,
        };
        if (item?.exch_seg === 'NFO') {
          prefs.orderForm_lots = lots.toString();
        } else {
          prefs.orderForm_quantity = quantity.toString();
        }
        if (token) {
          try {
            await putPreferences(token, prefs);
          } catch (e) {
            console.warn('Failed to save preferences:', e);
          }
        }
        Object.entries(prefs).forEach(([key, value]) => localStorage.setItem(key, value));
      };
      savePreferences();
    }
  }, [transactionType, orderType, productType, price, quantity, lots, loaded, item?.exch_seg, algoMode, activationPoint, stopLossPrice, breakEvenPrice, trailingJump]);

  // Update trading mode when algoMode changes
  useEffect(() => {
    if (loaded) {
      const updateTradingMode = async () => {
        const token = localStorage.getItem('auth_token_v1');
        if (token) {
          try {
            await putTradingMode(token, algoMode ? 'algo' : 'manual');
          } catch (e) {
            console.warn('Failed to update trading mode:', e);
          }
        }
      };
      updateTradingMode();
    }
  }, [algoMode, loaded]);

  // Map UI product types to backend values
  function mapProduct(pt) {
    // User requested DELIVERY, CARRYFORWARD, INTRADAY
    // backend product types are delivery or intraday — map accordingly
    // Treat both DELIVERY and CARRYFORWARD as delivery semantics on the backend
    if (pt === 'DELIVERY') return 'DELIVERY';
    if (pt === 'CARRYFORWARD') return 'DELIVERY';
    return 'INTRADAY';
  }

  async function handleSubmit(ev) {
    ev.preventDefault();
    setSubmitting(true);
    setError(null);
    setSuccess(null);
    if (!item) {
      setError('No symbol selected in watchlist');
      setSubmitting(false);
      return;
    }
    try {
      let margin = 0;
      const token = localStorage.getItem('auth_token_v1');
      const actualQuantity = item?.exch_seg === 'NFO' ? parseInt(lots || '1') * parseInt(item.lotsize || 1) : parseInt(quantity || '1');

      let adjustedPrice = price;
      const ltpKey = `${item.exch_seg}:${String(item.token)}`;
      const currentLtp = ltpMap[ltpKey]?.ltp;
      if (orderType === 'LIMIT') {
        if (currentLtp) {
          const enteredPrice = parseFloat(price);
          if (transactionType === 'BUY' && enteredPrice > currentLtp) {
            adjustedPrice = String(currentLtp);
          } else if (transactionType === 'SELL' && enteredPrice < currentLtp) {
            adjustedPrice = String(currentLtp);
          }
        }
      }
      const effectivePrice = orderType === 'MARKET' ? currentLtp : parseFloat(adjustedPrice);

      // Validate holdings/positions for SELL orders and BUY orders in intraday
      if (transactionType === 'SELL') {
        if (productType === 'INTRADAY') {
          // For intraday, check positions
          const positionsData = await getPositions(token);
          const position = positionsData.positions.find(p => p.instrument_token === item.token && p.exch_seg === item.exch_seg);
          const positionQuantity = position?.quantity || 0;
          const absPositionQuantity = Math.abs(positionQuantity);

          if (actualQuantity <= absPositionQuantity) {
            // No margin needed, just reducing position
          } else {
            // No funds check for extra quantity in intraday SELL
          }
        } else {
          // For delivery, check holdings
          const holdingsData = await getHoldings(token);
          const holding = holdingsData.holdings.find(h => h.symboltoken === String(item.token) && h.exchange === item.exch_seg);
          const availableQuantity = holding?.quantity || 0;

          if (availableQuantity < actualQuantity) {
            setError(`Insufficient holdings. Available: ${availableQuantity}, Required: ${actualQuantity}`);
            setSubmitting(false);
            return;
          }
        }
      } else if (transactionType === 'BUY') {
        // For BUY orders, check if there's a short position to reduce first
        const positionsData = await getPositions(token);
        console.log('All positions:', positionsData.positions);
        console.log('Looking for token:', item.token, 'exchange:', item.exch_seg);
        const position = positionsData.positions.find(p => p.instrument_token === item.token && p.exch_seg === item.exch_seg);
        console.log('Found position:', position);
        
        // Also check for positions with same symbol but different product types
        const allMatchingPositions = positionsData.positions.filter(p => p.instrument_token === item.token && p.exch_seg === item.exch_seg);
        console.log('All matching positions for this instrument:', allMatchingPositions);
        allMatchingPositions.forEach((pos, index) => {
          console.log(`Position ${index}: product=${pos.product}, quantity=${pos.quantity}`);
        });
        
        // Sum all quantities for the same instrument across different product types
        const totalPositionQuantity = allMatchingPositions.reduce((sum, pos) => sum + (pos.quantity || 0), 0);
        console.log('Total position quantity (sum of all products):', totalPositionQuantity, 'Buy quantity:', actualQuantity);

        // Find the actual short position (negative quantity)
        const shortPositions = allMatchingPositions.filter(p => p.quantity < 0);
        const totalShortQuantity = shortPositions.reduce((sum, pos) => sum + Math.abs(pos.quantity), 0);
        
        console.log('Short positions found:', shortPositions.length, 'Total short qty:', totalShortQuantity);
        
        if (totalShortQuantity > 0) {
          // There are short positions, check if BUY can reduce them
          if (actualQuantity <= totalShortQuantity) {
            // No margin needed, just reducing short position
            console.log('No funds needed - covering short position');
            margin = 0;
          } else {
            // Calculate margin for extra quantity beyond short covering
            const extraQuantity = actualQuantity - totalShortQuantity;
            margin = effectivePrice * extraQuantity;
            console.log('Partial short cover. Extra qty:', extraQuantity, 'Margin needed:', margin);
            if (margin > fundsAvailable) {
              setError(`Insufficient funds for extra quantity. Required: ₹${margin.toFixed(2)}, Available: ₹${fundsAvailable.toFixed(2)}`);
              setSubmitting(false);
              return;
            }
          }
        } else {
          // No short position, full margin required
          console.log('No short position found. Full margin required:', effectivePrice * actualQuantity);
          margin = effectivePrice * actualQuantity;
          if (margin > fundsAvailable) {
            setError(`Insufficient funds. Required: ₹${margin.toFixed(2)}, Available: ₹${fundsAvailable.toFixed(2)}`);
            setSubmitting(false);
            return;
          }
        }
      }

      const payload = {
        tradingsymbol: item.symbol,
        symboltoken: String(item.token),
        transactiontype: transactionType,
        exchange: item.exch_seg,
        ordertype: orderType === 'MARKET' ? 'MARKET' : 'LIMIT',
        producttype: mapProduct(productType),
        price: orderType === 'MARKET' ? '' : adjustedPrice,
        quantity: String(actualQuantity),
      };
      
      // Add trailing stop-loss parameters only if they have values
      if (activationPoint && activationPoint !== '') {
        payload.activation_point = parseFloat(activationPoint);
      }
      if (stopLossPrice && stopLossPrice !== '') {
        payload.stop_loss_points = parseFloat(stopLossPrice);
      }
      if (breakEvenPrice && breakEvenPrice !== '') {
        payload.break_even_points = parseFloat(breakEvenPrice);
      }
      if (trailingJump !== null && trailingJump !== undefined && trailingJump !== '') {
        payload.trailing_jump = parseFloat(trailingJump);
      }
      
      console.log('Order payload with trailing params:', payload);
      await placeOrder(token, payload);
      // Refresh funds data after successful order placement
      await refreshFunds();
      setSuccess('Order placed');
      if (onClose) onClose(true);
    } catch (e) {
      console.error('Place order failed', e);
      setError(e?.message || String(e));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="order-form-container">
      <form className="order-form" onSubmit={handleSubmit}>
        <div className="order-form-header">
          <h3 style={{display:'flex',alignItems:'center',gap:12}}>Place Order
            <label style={{marginLeft:8,display:'flex',alignItems:'center',gap:6,fontSize:12}} title="Toggle between manual order and algo/webhook mode">
              <input type="checkbox" checked={algoMode} onChange={() => setAlgoMode(!algoMode)} />
              <span style={{marginLeft:6}}>{algoMode ? 'Algo' : 'Manual'}</span>
            </label>
          </h3>
        </div>

        <div className="form-grid">
          <div className="input-group">
            <label className="label">Side</label>
            <div className="transaction-switch" style={{display:'flex',alignItems:'center',gap:8}}>
              <span className={`switch-label ${transactionType === 'BUY' ? 'active' : ''}`}>BUY</span>
              <label className="switch" style={{margin:'0 8px'}}>
                <input type="checkbox" checked={transactionType === 'SELL'} onChange={() => setTransactionType(transactionType === 'SELL' ? 'BUY' : 'SELL')} />
                <span className="slider"></span>
              </label>
              <span className={`switch-label ${transactionType === 'SELL' ? 'active' : ''}`}>SELL</span>
            </div>
          </div>

          <div className="input-group">
            <label className="label">{item?.exch_seg === 'NFO' ? 'Lots' : 'Quantity'}</label>
            <input type="text" value={item?.exch_seg === 'NFO' ? lots : quantity} onChange={e => {
              const val = e.target.value;
              const num = val === '' ? '' : parseInt(val) || 1;
              item?.exch_seg === 'NFO' ? setLots(num) : setQuantity(num);
            }} />
            {item?.exch_seg === 'NFO' && <div style={{fontSize: '0.8em', color: 'white', marginTop: '4px'}}>Lot size: {lotSize || item.lotsize}</div>}
          </div>

          <div className="input-group">
            <label className="label">Order Type</label>
            <select value={orderType} onChange={e => setOrderType(e.target.value)}>
              <option value="MARKET">Market</option>
              <option value="LIMIT">Limit</option>
            </select>
          </div>

          <div className="input-group">
            <label className="label">Price</label>
            <input type="text" value={price} onChange={e => setPrice(e.target.value)} disabled={orderType === 'MARKET'} placeholder={orderType === 'MARKET' ? 'Market' : 'Limit price'} />
          </div>

          <div className="input-group">
            <label className="label">Product</label>
            <select value={productType} onChange={e => setProductType(e.target.value)}>
              {item?.exch_seg === 'NSE' ? (
                <>
                  <option value="DELIVERY">DELIVERY</option>
                  <option value="INTRADAY">INTRADAY</option>
                </>
              ) : item?.exch_seg === 'NFO' ? (
                <>
                  <option value="CARRYFORWARD">CARRYFORWARD</option>
                  <option value="INTRADAY">INTRADAY</option>
                </>
              ) : (
                <>
                  <option value="DELIVERY">DELIVERY</option>
                  <option value="CARRYFORWARD">CARRYFORWARD</option>
                  <option value="INTRADAY">INTRADAY</option>
                </>
              )}
            </select>
          </div>

          <div className="input-group" style={{alignSelf:'end'}}>
            <label className="label">&nbsp;</label>
            <button type="submit" className={`btn-primary ${transactionType === 'BUY' ? 'btn-buy' : 'btn-sell'}`} disabled={submitting || !item || algoMode}>{submitting ? 'Placing…' : 'Place Order'}</button>
            {algoMode && <div style={{fontSize:12,color:'#ccc',marginTop:6}}>Algo mode enabled — use TradingView webhook to place orders</div>}
          </div>
        </div>

        {error && <div className="message error" style={{marginTop:10}}>{error}</div>}
        {success && <div className="message success" style={{marginTop:10}}>{success}</div>}

      </form>

      {/* Trailing Stop-Loss Configuration */}
      <div style={{marginTop: 20, padding: 15, backgroundColor: '#2c3e50', borderRadius: 5}}>
        <h4 style={{marginTop: 0, marginBottom: 15, color: '#ecf0f1'}}>Trailing Stop-Loss (Optional - All in Points)</h4>
        <div className="form-grid" style={{gridTemplateColumns: 'repeat(2, 1fr)', gap: 10}}>
          <div className="input-group">
            <label className="label" title="Activation Point: Price points from entry to activate trailing">AP (Activation pts)</label>
            <input 
              type="text" 
              value={activationPoint} 
              onChange={e => setActivationPoint(e.target.value)} 
              placeholder="e.g., 5"
            />
          </div>
          
          <div className="input-group">
            <label className="label" title="Stop Loss: Points from entry (entry-SL for long, entry+SL for short)">SL (Stop Loss pts)</label>
            <input 
              type="text" 
              value={stopLossPrice} 
              onChange={e => setStopLossPrice(e.target.value)} 
              placeholder="e.g., 5"
            />
          </div>
          
          <div className="input-group">
            <label className="label" title="Break Even: Points from entry (entry+BE for long, entry-BE for short)">BE (Break Even pts)</label>
            <input 
              type="text" 
              value={breakEvenPrice} 
              onChange={e => setBreakEvenPrice(e.target.value)} 
              placeholder="e.g., 0"
            />
          </div>
          
          <div className="input-group">
            <label className="label" title="Trailing Jump: Points to trail by (0=close at AP, null=move to BE)">TJ (Trailing pts)</label>
            <input 
              type="text" 
              value={trailingJump} 
              onChange={e => setTrailingJump(e.target.value)} 
              placeholder="e.g., 2 or 0"
            />
          </div>
        </div>
        <div style={{fontSize: 11, color: '#95a5a6', marginTop: 10, lineHeight: 1.5}}>
          <strong>All values in POINTS from entry:</strong><br/>
          • SL: Long=(entry-SL), Short=(entry+SL)<br/>
          • BE: Long=(entry+BE), Short=(entry-BE)<br/>
          • If LTP hits SL → close position<br/>
          • If LTP hits AP & TJ=null → move SL to BE<br/>
          • If LTP hits AP & TJ&gt;0 → activate trailing with TJ points<br/>
          • If LTP hits AP & TJ=0 → close position at AP
        </div>
      </div>
    </div>
  );
}
