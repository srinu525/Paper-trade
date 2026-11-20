
import React, { useState } from 'react';
import OrdersTable from './OrdersTable.jsx';
import PositionsTable from './PositionsTable.jsx';
import HoldingsTable from './HoldingsTable.jsx';
import TradeBookTable from './TradeBookTable.jsx';
import PnLTable from './PnLTable.jsx';
import NseMarketData from './NseMarketData.jsx';
import ScannerResults from './ScannerResults.jsx';

export default function OrderTable() {
  const [activeTab, setActiveTab] = useState('Positions');

  const tabs = ['Orders', 'Positions', 'Holdings', 'TradeBook', 'P&L Report', 'NSE Market', 'Strong Uptrends'];

  const renderTableContent = () => {
    switch (activeTab) {
      case 'Orders':
        return <OrdersTable />;
      case 'Positions':
        return <PositionsTable />;
      case 'Holdings':
        return <HoldingsTable />;
      case 'TradeBook':
        return <TradeBookTable />;
      case 'P&L Report':
        return <PnLTable />;
      case 'NSE Market':
        return <NseMarketData />;
      case 'Strong Uptrends':
        return <ScannerResults />;
      default:
        return null;
    }
  };

  return (
    <div className="order-table-container" style={{ marginTop: '6px' }}>
      <div className="tab-buttons" style={{ marginBottom: '4px', padding: '4px 6px' }}>
        {tabs.map(tab => (
          <button
            key={tab}
            className={`btn ${activeTab === tab ? 'btn-primary' : 'btn-light'} btn-sm`}
            style={{ marginRight: '8px' }}
            onClick={() => setActiveTab(tab)}
          >
            {tab}
          </button>
        ))}
      </div>
      {renderTableContent()}
    </div>
  );
}
