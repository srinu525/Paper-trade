// src/contexts/WatchlistContext.jsx
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { getWatchlist, putWatchlist, BACKEND_BASE, buildWebSocketUrl } from "../lib/AuthClient.js";

export const MAX_WATCHLIST = 14;

const WatchlistCtx = createContext(null);

function useDebounceFn(fn, delay = 500) {
  const t = useRef();
  return useCallback((...args) => {
    clearTimeout(t.current);
    t.current = setTimeout(() => fn(...args), delay);
  }, [fn, delay]);
}

const keyOf = (it) => it ? `${it.exch_seg || "NSE"}:${it.token}` : null;

export function WatchlistProvider({ token, children }) {
  const [items, setItems] = useState([]);            // full watchlist (max MAX_WATCHLIST)
  const [selected, setSelected] = useState(null);    // active instrument for OrderForm
  const itemsRef = useRef([]);                       // latest items without re-render capture
  const [msg, setMsg] = useState("");
  const [ltpMap, setLtpMap] = useState({});
  const [positionsTokens, setPositionsTokens] = useState([]);
  const [holdingsTokens, setHoldingsTokens] = useState([]);
  const [ordersTokens, setOrdersTokens] = useState([]);

  const wsRef = useRef(null);
  const reconnectTimer = useRef(null);
  const hasConnectedRef = useRef(false);  // guard against dev double-mount

  // keep itemsRef in sync
  useEffect(() => { itemsRef.current = items; }, [items]);

  // load watchlist after login
  useEffect(() => {
    let alive = true;
    (async () => {
      if (!token) { setItems([]); setSelected(null); return; }
      try {
        const data = await getWatchlist(token);
        if (!alive) return;
        const list = (Array.isArray(data.items) ? data.items : []).slice(0, MAX_WATCHLIST);
        setItems(list);
        setSelected(list.length > 0 ? list[0] : null);
        setMsg("");
      } catch (e) {
        console.error(e);
        if (!alive) return;
        setMsg("Failed to load your watchlist");
      }
    })();
    return () => { alive = false; };
  }, [token]);

  const pushServer = useCallback(async (list) => {
    if (!token) return;
    try { await putWatchlist(token, list); setMsg(""); }
    catch (e) { console.error(e); setMsg("Sync failed — will retry on next change"); }
  }, [token]);

  const pushServerDebounced = useDebounceFn(pushServer, 500);

  const addOne = useCallback((newItem) => {
    if (!newItem) return;
    const current = itemsRef.current;
    if (current.some(it => keyOf(it) === keyOf(newItem))) {
      setSelected(newItem); // already present → just select it
      setMsg("");
      return;
    }
    if (current.length >= MAX_WATCHLIST) {
      setMsg(`Watchlist is limited to ${MAX_WATCHLIST} instruments`);
      return;
    }
    const next = [...current, newItem];
    setItems(next);
    setSelected(sel => sel || newItem);
    setMsg("");
    pushServerDebounced(next);
  }, [pushServerDebounced]);

  const removeOne = useCallback((target) => {
    const current = itemsRef.current;
    if (!target) return;
    const next = current.filter(it => keyOf(it) !== keyOf(target));
    setItems(next);
    setMsg("");
    setSelected(sel => (sel && keyOf(sel) === keyOf(target)) ? (next[0] || null) : sel);
    pushServerDebounced(next);
  }, [pushServerDebounced]);

  const selectOne = useCallback((target) => {
    if (!target) return;
    setSelected(target);
  }, []);

  // send current tokens to server (subscribe/unsubscribe) without reconnecting
  const sendSet = useCallback(() => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    const items = [];
    const seen = new Set();

    // Helper to add unique items
    const addUnique = (token, exch_seg) => {
      if (!token) return;
      const key = `${exch_seg}:${token}`;
      if (!seen.has(key)) {
        seen.add(key);
        items.push({token: String(token), exch_seg: String(exch_seg)});
      }
    };

    // Keep the two headline indices on the shared live feed for the top bar.
    addUnique('99926000', 'NSE'); // NIFTY 50 index
    addUnique('99919000', 'BSE'); // SENSEX index

    itemsRef.current.forEach(it => addUnique(it.token, it.exch_seg || "NSE"));
    positionsTokens.forEach(token => addUnique(token.token, token.exch_seg));
    holdingsTokens.forEach(token => addUnique(token.token, token.exch_seg));
    ordersTokens.forEach(token => addUnique(token.token, token.exch_seg));

    console.log('Sending subscription for unique tokens:', items.map(i => `${i.exch_seg}:${i.token}`));
    try {
      ws.send(JSON.stringify({ type: "set", items }));
    } catch (e) {
      console.error('Failed to send set message:', e);
    }
  }, [positionsTokens, holdingsTokens, ordersTokens]);

  // Force-send subscriptions immediately (not debounced)
  const forceSendSet = useCallback(() => {
    try { sendSet(); } catch (e) { console.error('forceSendSet failed', e); }
  }, [sendSet]);

  const sendSetDebounced = useDebounceFn(sendSet, 300);

  // connect when token is available; reconnect if token changes
  useEffect(() => {
    let active = true;

    if (!token) {
      // close connection if no token
      try { wsRef.current?.close(); } catch {}
      wsRef.current = null;
      hasConnectedRef.current = false;
      return () => { active = false; };
    }

    if (hasConnectedRef.current) return; // already connected for this token
    hasConnectedRef.current = true;

    function connectWS() {
      if (!active) return;
      // close any stale ws
      try { wsRef.current?.close(); } catch {}
      const url = buildWebSocketUrl('ws/ltp') + `?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!active) { ws.close(); return; }
        console.log('WebSocket connected, sending subscriptions...');
        // Backend auto-subscribes, but also send frontend tokens for watchlist updates
        setTimeout(() => { if (active) sendSet(); }, 100);
      };
      ws.onmessage = (ev) => {
        if (!active) return;
        try {
          const msg = JSON.parse(ev.data);
          // Broadcast order events to UI consumers
          if (msg?.type === 'order' && msg?.order) {
            try { window.dispatchEvent(new CustomEvent('order_received', { detail: msg.order })); } catch (e) { console.error('order event dispatch failed', e); }
            return;
          }
          // Broadcast trade events to UI consumers
          if (msg?.type === 'trade' && msg?.trade) {
            try { window.dispatchEvent(new CustomEvent('trade_received', { detail: msg.trade })); } catch (e) { console.error('trade event dispatch failed', e); }
            return;
          }
          // Broadcast portfolio update events to UI consumers
          if (msg?.type === 'portfolio_update') {
            console.log('[WS] Portfolio update received:', msg);
            try { window.dispatchEvent(new CustomEvent('portfolio_update_received', { detail: msg })); } catch (e) { console.error('portfolio_update event dispatch failed', e); }
            return;
          }
          if (msg?.type === "ltp" && msg?.token && msg?.exchange_type) {
            const exch_seg = {1:"NSE",2:"NFO",3:"BSE",4:"BFO"}[msg.exchange_type] || "NSE";
            const key = `${exch_seg}:${String(msg.token)}`;
            setLtpMap(m => ({
              ...m,
              [key]: {
                ...m[key],
                ltp: Number(msg.ltp),
                previousClose: Number(msg.previous_close) > 0
                  ? Number(msg.previous_close)
                  : m[key]?.previousClose,
              },
            }));
          }
        } catch {}
      };
      ws.onclose = (ev) => {
        if (!active) return;
        console.log('WebSocket closed, reconnecting...', ev.code, ev.reason);
        hasConnectedRef.current = false; // allow reconnection
        setLtpMap({}); // Clear LTP data on disconnect
        clearTimeout(reconnectTimer.current);
        reconnectTimer.current = setTimeout(() => {
          if (active) {
            hasConnectedRef.current = true;
            connectWS();
          }
        }, 1500);
      };
      ws.onerror = (err) => {
        if (!active) return;
        console.error('WebSocket error:', err);
        try { ws.close(); } catch {}
      };
    }

    connectWS();
    return () => {
      active = false;
      hasConnectedRef.current = false;
      clearTimeout(reconnectTimer.current);
      try { wsRef.current?.close(); } catch {}
      wsRef.current = null;
    };
  }, [token]); // depend on token to reconnect when it changes

  // Send updates when watchlist changes (backend handles initial subscription)
  useEffect(() => { sendSetDebounced(); }, [items, sendSetDebounced]);

const value = useMemo(() => ({
  item: selected, items, addOne, removeOne, selectOne, msg, setMsg, ltpMap, setPositionsTokens, setHoldingsTokens, setOrdersTokens, forceSendSet,
}), [selected, items, addOne, removeOne, selectOne, msg, ltpMap, setPositionsTokens, setHoldingsTokens, setOrdersTokens, forceSendSet]);

  return <WatchlistCtx.Provider value={value}>{children}</WatchlistCtx.Provider>;
}

export function useWatchlist() {
  const ctx = useContext(WatchlistCtx);
  if (!ctx) throw new Error("useWatchlist must be used inside <WatchlistProvider>");
  return ctx;
}
