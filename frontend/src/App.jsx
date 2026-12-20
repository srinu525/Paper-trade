// src/App.jsx
import React, { useCallback, useState, useEffect } from "react";
import SymbolSearch from "./components/SymbolSearch.jsx";
import AuthGate from "./components/AuthGate.jsx";
import Watchlist from "./components/Watchlist.jsx";
import Navbar from "./components/Navbar.jsx";
import OrderTable from "./components/OrderTable.jsx";
import { ToastProvider } from "./components/Toast.jsx";
import { WatchlistProvider, useWatchlist } from "./contexts/WatchlistContext.jsx";
import { FundsProvider } from "./contexts/FundsContext.jsx";
import { BACKEND_BASE, setGlobalLogoutHandler } from "./lib/AuthClient.js";
import OrderForm from "./components/OrderForm.jsx";
import HistoricalData from "./components/HistoricalData.jsx";




const TOKEN_KEY = "auth_token_v1";

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) || "");
  const [email, setEmail] = useState(() => localStorage.getItem("user_email") || "");
  const [sessionExpired, setSessionExpired] = useState(false);
  const [backendStatus, setBackendStatus] = useState("online");

  useEffect(() => {
    const checkBackend = async () => {
      try {
        const response = await fetch(`${BACKEND_BASE}/health`);
        if (!response.ok) {
          setBackendStatus("offline");
        }
      } catch (error) {
        setBackendStatus("offline");
      }
    };
    checkBackend();
  }, []);

  const onLogin = useCallback((newToken, newEmail) => {
    console.log('[App] onLogin called with token:', newToken ? 'present' : 'missing', 'email:', newEmail);
    localStorage.setItem(TOKEN_KEY, newToken);
    localStorage.setItem("user_email", newEmail);
    localStorage.setItem("login_time", Date.now().toString());
    setToken(newToken);
    setEmail(newEmail);
    setSessionExpired(false);
    console.log('[App] onLogin state updated');
  }, []);

  const logout = useCallback(async (manual = false) => {
    if (manual && token) {
      try {
        await fetch(`${BACKEND_BASE}/auth/logout`, {
          method: 'POST',
          headers: { 'Authorization': `Bearer ${token}` }
        });
      } catch (err) {
        console.error('Logout API call failed:', err);
      }
    }
    
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem("user_email");
    localStorage.removeItem("login_time");
    setToken("");
    setEmail("");
    setSessionExpired(!manual);
  }, [token]);

  // Set global logout handler
  useEffect(() => {
    setGlobalLogoutHandler(logout);
  }, [logout]);

  // Check session expiration every minute
  useEffect(() => {
    if (!token) return;
    
    const checkSession = () => {
      const loginTime = localStorage.getItem("login_time");
      if (loginTime) {
        const elapsed = Date.now() - parseInt(loginTime);
        const sixHours = 6 * 60 * 60 * 1000; // 6 hours in milliseconds
        
        if (elapsed >= sixHours) {
          logout(false); // Auto logout
        }
      }
    };
    
    const interval = setInterval(checkSession, 60000); // Check every minute
    return () => clearInterval(interval);
  }, [token, logout]);

  return (
    <ToastProvider>
      <div className="app">
        {backendStatus === "offline" && (
          <div
            className="backend-offline-banner"
            style={{
              background: "#f8d7da",
              color: "#721c24",
              padding: "10px",
              textAlign: "center",
              marginBottom: "10px",
            }}
          >
            The backend is currently offline. Please start the backend server by running 'npm run start:backend' in the frontend directory.
          </div>
        )}
        {!token ? (
          <div>
            {sessionExpired && (
              <div className="session-expired-banner" style={{
                background: '#ff6b6b',
                color: 'white',
                padding: '10px',
                textAlign: 'center',
                marginBottom: '10px'
              }}>
                Session expired after 6 hours. Please login again.
              </div>
            )}
            <AuthGate onLogin={onLogin} />
          </div>
        ) : (
          <WatchlistProvider token={token}>
            <FundsProvider token={token}>
              <AuthedLayout logout={logout} email={email} token={token} />
            </FundsProvider>
          </WatchlistProvider>
        )}
      </div>
    </ToastProvider>
  );
}

// Separate component so hooks are always called under the provider
function AuthedLayout({ logout, email, token }) {
  const { addOne } = useWatchlist();

  return (
    <>
      <Navbar email={email} onLogout={() => logout(true)} />
      <div className="layout">
        <aside className="panel sidebar">
          <div className="sidebar-content">
            <div className="section-heading">
              <span className="eyebrow">WORKSPACE</span>
              <h2>Trade setup</h2>
              <p>Find a symbol and place an order.</p>
            </div>
            <SymbolSearch backend={BACKEND_BASE} token={token} onAddOne={addOne} />
            <OrderForm />
          </div>
        </aside>
        <main className="panel">
          <Watchlist />
          <HistoricalData />
          <OrderTable token={token} backend={BACKEND_BASE} />
        </main>
      </div>
    </>
  );
}
