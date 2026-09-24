 import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { getPositions, getHoldings, getPortfolioSummary } from '../lib/AuthClient.js';
import { useWatchlist } from './WatchlistContext.jsx';

const FundsContext = createContext();

export const useFunds = () => useContext(FundsContext);

export const FundsProvider = ({ children }) => {
  const [portfolioData, setPortfolioData] = useState({
    total_invested: 0,
    total_pnl: 0,
    settled_pnl: 0,
    funds_available: 1000000,
    current_value: 0
  });
  const [positions, setPositions] = useState([]);
  const [holdings, setHoldings] = useState([]);
  const { ltpMap, setPositionsTokens, setHoldingsTokens } = useWatchlist();

  // Load positions, holdings, and portfolio summary
  useEffect(() => {
    const loadData = async () => {
      const token = localStorage.getItem('auth_token_v1');
      if (!token) return;

      try {
        const [positionsData, holdingsData, portfolioSummary] = await Promise.all([
          getPositions(token),
          getHoldings(token),
          getPortfolioSummary(token)
        ]);
        const positions = positionsData.positions || [];
        const holdings = holdingsData.holdings || [];
        setPositions(positions);
        setHoldings(holdings);
        
        // Set all portfolio data from backend
        setPortfolioData(portfolioSummary);

        // Set tokens for WebSocket subscription
        const positionsTokens = positions.map(p => ({ token: p.instrument_token, exch_seg: p.exch_seg }));
        const holdingsTokens = holdings.map(h => ({ token: h.instrument_token, exch_seg: h.exch_seg }));
        setPositionsTokens(positionsTokens);
        setHoldingsTokens(holdingsTokens);
      } catch (error) {
        console.error('Error loading positions and holdings:', error);
      }
    };

    loadData();
  }, []);

  // Update P/L with live LTP data (keeping backend data as base)
  useEffect(() => {
    if (positions.length === 0 && holdings.length === 0) return;
    
    let livePL = portfolioData.total_pnl;
    
    // Only update if we have live LTP data
    if (Object.keys(ltpMap).length > 0) {
      let positionsPL = 0;
      positions.forEach(position => {
        const ltpKey = `${position.exch_seg}:${String(position.instrument_token)}`;
        const liveLtp = ltpMap[ltpKey]?.ltp;
        if (liveLtp) {
          const pnl = (liveLtp - position.avgPrice) * position.quantity;
          positionsPL += pnl;
        }
      });

      let holdingsPL = 0;
      holdings.forEach(holding => {
        const ltpKey = `${holding.exch_seg}:${String(holding.instrument_token)}`;
        const liveLtp = ltpMap[ltpKey]?.ltp;
        if (liveLtp) {
          const currentValue = liveLtp * holding.quantity;
          const pnl = currentValue - holding.invested;
          holdingsPL += pnl;
        }
      });
      
      if (positionsPL !== 0 || holdingsPL !== 0) {
        livePL = Number((positionsPL + holdingsPL).toFixed(2));
      }
    }
    
    setPortfolioData(prev => ({ ...prev, total_pnl: livePL }));
  }, [positions, holdings, ltpMap, portfolioData.total_pnl]);

  const fundsAvailable = portfolioData.funds_available;
  const investedAmount = portfolioData.total_invested;
  const totalPL = portfolioData.total_pnl;
  const settledPL = portfolioData.settled_pnl || 0;
  const currentValue = investedAmount + totalPL;



  const refreshFunds = useCallback(async () => {
    const token = localStorage.getItem('auth_token_v1');
    if (!token) return;

    try {
      const [positionsData, holdingsData, portfolioSummary] = await Promise.all([
        getPositions(token),
        getHoldings(token),
        getPortfolioSummary(token)
      ]);
      setPositions(positionsData.positions || []);
      setHoldings(holdingsData.holdings || []);
      setPortfolioData(portfolioSummary);
      
      // Update tokens for WebSocket subscription
      const positionsTokens = (positionsData.positions || []).map(p => ({ token: p.instrument_token, exch_seg: p.exch_seg }));
      const holdingsTokens = (holdingsData.holdings || []).map(h => ({ token: h.instrument_token, exch_seg: h.exch_seg }));
      setPositionsTokens(positionsTokens);
      setHoldingsTokens(holdingsTokens);
    } catch (error) {
      console.error('Error refreshing funds:', error);
    }
  }, [setPositionsTokens, setHoldingsTokens]);

  // Listen for portfolio updates from WebSocket
  useEffect(() => {
    const handlePortfolioUpdate = () => {
      console.log('Portfolio update received, refreshing funds...');
      refreshFunds();
    };

    window.addEventListener('portfolio_update_received', handlePortfolioUpdate);
    return () => window.removeEventListener('portfolio_update_received', handlePortfolioUpdate);
  }, [refreshFunds]);

  // Auto-refresh funds every 60 seconds as fallback (event-driven updates via WebSocket are primary)
  useEffect(() => {
    const interval = setInterval(refreshFunds, 60000);
    return () => clearInterval(interval);
  }, [refreshFunds]);

  return (
    <FundsContext.Provider value={{
      fundsAvailable,
      investedAmount,
      totalPL,
      settledPL,
      currentValue,
      refreshFunds
    }}>
      {children}
    </FundsContext.Provider>
  );
};
