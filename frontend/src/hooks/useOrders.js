import { useState, useEffect, useCallback } from 'react';
import { getOrders } from '../lib/AuthClient.js';

export function useOrders() {
  const [orders, setOrders] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Normalize order objects
  const normalizeOrder = useCallback((o) => {
    if (!o) return o;
    return {
      ...o,
      oid: o.oid != null ? Number(o.oid) : o.oid,
      quantity: o.quantity != null ? Number(o.quantity) : o.quantity,
      price: o.price != null ? Number(o.price) : o.price,
      status: o.status != null ? String(o.status) : o.status,
    };
  }, []);

  // Filter orders: show all orders from today, and only pending orders from previous days
  const filterOrders = useCallback((orders) => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return orders.filter(order => {
      const orderDate = new Date(order.created_at || 0);
      orderDate.setHours(0, 0, 0, 0);
      const isToday = orderDate.getTime() === today.getTime();
      const isPending = order.status?.toLowerCase() === 'pending';
      return isToday || isPending;
    });
  }, []);

  // Sort orders by status and time
  const sortOrders = useCallback((orders) => {
    const statusOrder = { 'pending': 1, 'partial': 2, 'completed': 3, 'canceled': 4 };
    return orders.sort((a, b) => {
      const aStatus = statusOrder[a.status?.toLowerCase()] || 5;
      const bStatus = statusOrder[b.status?.toLowerCase()] || 5;
      if (aStatus !== bStatus) return aStatus - bStatus;
      const aTime = new Date(a.created_at || 0);
      const bTime = new Date(b.created_at || 0);
      return bTime - aTime;
    });
  }, []);

  const refreshOrders = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const token = localStorage.getItem('auth_token_v1');
      if (!token) return;
      
      const data = await getOrders(token);
      const list = Array.isArray(data) ? data : (data.orders || data);
      const processedOrders = filterOrders(sortOrders(list.map(normalizeOrder)));
      setOrders(processedOrders);
    } catch (e) {
      console.error('Failed to load orders', e);
      setError('Failed to load orders');
    } finally {
      setLoading(false);
    }
  }, [normalizeOrder, filterOrders, sortOrders]);

  const updateOrder = useCallback((updatedOrder) => {
    const normalized = normalizeOrder(updatedOrder);
    setOrders(prev => {
      const existingIndex = prev.findIndex(o => String(o.oid) === String(normalized.oid));
      if (existingIndex !== -1) {
        const newOrders = [...prev];
        newOrders[existingIndex] = normalized;
        return filterOrders(sortOrders(newOrders));
      } else {
        return filterOrders(sortOrders([...prev, normalized]));
      }
    });
  }, [normalizeOrder, filterOrders, sortOrders]);

  // Load orders on mount
  useEffect(() => {
    refreshOrders();
  }, [refreshOrders]);

  // Listen for order updates
  useEffect(() => {
    const handleOrderUpdate = (ev) => {
      updateOrder(ev.detail);
    };

    window.addEventListener('order_received', handleOrderUpdate);
    return () => window.removeEventListener('order_received', handleOrderUpdate);
  }, [updateOrder]);

  return {
    orders,
    loading,
    error,
    refreshOrders,
    updateOrder
  };
}