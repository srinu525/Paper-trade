// src/lib/authClient.js
// If VITE_BACKEND_URL is set use it; otherwise use relative paths so the dev-server
// (or a reverse proxy / tunnel like ngrok) can forward requests. Using an absolute
// `http://localhost:5000` breaks public URLs because remote browsers will try to
// reach their own localhost instead of the developer's backend.
export let BACKEND_BASE = import.meta.env.VITE_BACKEND_URL ?? "";

// If BACKEND_BASE points to localhost but the app is running from a remote
// origin (e.g. an ngrok public URL), prefer relative paths so the dev-server
// proxy can forward requests. This avoids the browser trying to reach the
// client's own localhost and hitting Private Network Access restrictions.
try {
  if (BACKEND_BASE) {
    const isLocal = /localhost|127\.0\.0\.1/.test(BACKEND_BASE);
    const runningOnLocalhost = typeof window !== 'undefined' && /localhost|127\.0\.0\.1/.test(window.location.hostname);
    if (isLocal && !runningOnLocalhost) {
      BACKEND_BASE = ""; // use relative paths
    }
  }
} catch (e) {
  /* ignore in non-browser env */
}

// small helper to build url: returns relative path when BACKEND_BASE is empty
function baseUrl(path) {
  if (!BACKEND_BASE) return path;
  return `${BACKEND_BASE.replace(/\/+$/, '')}/${path.replace(/^\/+/, '')}`;
}

// Helper to build WebSocket URL that works with both absolute BACKEND_BASE and relative paths
export function buildWebSocketUrl(path) {
  let url;
  if (BACKEND_BASE) {
    // BACKEND_BASE is absolute (e.g., "http://example.com" or "https://example.com")
    url = BACKEND_BASE.replace(/^http/i, 'ws') + `/${path.replace(/^\/+/, '')}`;
  } else {
    // BACKEND_BASE is empty, use relative path with current window origin
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host;
    url = `${protocol}//${host}/${path.replace(/^\/+/, '')}`;
  }
  // Remove duplicate slashes
  return url.replace(/([^:]\/)\/+/g, '$1');
}

// Global session handler
let globalLogoutHandler = null;

export function setGlobalLogoutHandler(handler) {
  globalLogoutHandler = handler;
}

// Enhanced fetch with session handling
export async function authFetch(url, options = {}) {
  const response = await fetch(url, options);
  
  if (response.status === 401 && globalLogoutHandler) {
    globalLogoutHandler(false); // Auto logout
    throw new Error('Session expired');
  }
  
  return response;
}

export async function register(email, password) {
  try {
    const res = await fetch(baseUrl('/auth/register'), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password })
    });
    if (!res.ok) {
      const text = await res.text();
      // Try to parse JSON error
      try {
        const json = JSON.parse(text);
        throw new Error(json.detail || text);
      } catch (e) {
        throw new Error(text);
      }
    }
    return res.json();
  } catch (error) {
    // Re-throw with more context if it's a network error
    if (error instanceof TypeError && error.message.includes('fetch')) {
      throw new Error('Failed to fetch: Cannot connect to backend server');
    }
    throw error;
  }
}

export async function login(email, password) {
  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);
  const url = baseUrl('/auth/login');
  console.log('[AuthClient] login() - URL:', url);
  console.log('[AuthClient] login() - BACKEND_BASE:', BACKEND_BASE);
  try {
    console.log('[AuthClient] Sending login request...');
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString()
    });
    console.log('[AuthClient] login response status:', res.status, res.statusText);
    if (!res.ok) {
      const text = await res.text();
      console.error('[AuthClient] login failed, response:', text);
      // Try to parse JSON error
      try {
        const json = JSON.parse(text);
        throw new Error(json.detail || text);
      } catch (e) {
        throw new Error(text);
      }
    }
    const data = await res.json();
    console.log('[AuthClient] login successful, received token:', data.access_token ? 'yes' : 'no');
    return data;
  } catch (error) {
    console.error('[AuthClient] login error:', error);
    // Re-throw with more context if it's a network error
    if (error instanceof TypeError && error.message.includes('fetch')) {
      throw new Error('Failed to fetch: Cannot connect to backend server at ' + url);
    }
    throw error;
  }
}

export async function getWatchlist(token) {
  const res = await authFetch(baseUrl('/watchlist'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function putWatchlist(token, items) {
  const res = await authFetch(baseUrl('/watchlist'), {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ items })
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function placeOrder(token, body) {
  const res = await authFetch(baseUrl('/orders'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify(body)
  });
  if (!res.ok) {
    const text = await res.text();
    // try parse
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function updateOrder(token, oid, body) {
  const res = await authFetch(baseUrl(`/orders/${oid}`), {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify(body)
  });
  if (!res.ok) {
    const text = await res.text();
    // try parse
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function getOrders(token) {
  const res = await authFetch(baseUrl('/orders'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getTrades(token) {
  const res = await authFetch(baseUrl('/trades'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getPositions(token) {
  const res = await authFetch(baseUrl('/positions'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getHoldings(token) {
  const res = await authFetch(baseUrl('/holdings'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function getPreferences(token) {
  const res = await authFetch(baseUrl('/preferences'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json(); // { preferences: { key: value } }
}

export async function putPreferences(token, prefs) {
  const res = await authFetch(baseUrl('/preferences'), {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ preferences: prefs })
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

// Backwards-compatible single-key helpers using bulk endpoints
export async function getPreference(token, key) {
  const data = await getPreferences(token);
  return { value: data.preferences?.[key] };
}

export async function putPreference(token, key, value) {
  return putPreferences(token, { [key]: value });
}

export async function getPortfolioSummary(token) {
  const res = await authFetch(baseUrl('/portfolio/summary'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function searchSymbols(q, kind, exch, limit, use_db) {
  const params = new URLSearchParams({
    q: q || '',
    kind: kind || 'equity',
    exch: exch || '',
    limit: String(limit || 50),
    use_db: String(use_db || false),
  });
  const url = baseUrl(`/symbols?${params.toString()}`);
  const res = await authFetch(url);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

export async function resetAllData(token) {
  const res = await authFetch(baseUrl('/reset/reset'), {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function fetchCandles(token, { exchange, symboltoken, interval, fromdate, todate }, signal) {
  const res = await authFetch(baseUrl('/ohlc/candles'), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ exchange, symboltoken, interval, fromdate, todate }),
    signal
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function refreshAngelSession(token) {
  const res = await authFetch(baseUrl('/refresh-session'), {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function getTradingMode(token) {
  const res = await fetch(baseUrl('/trading-mode'), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function putTradingMode(token, mode) {
  const res = await fetch(baseUrl('/trading-mode'), {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`
    },
    body: JSON.stringify({ trading_mode: mode })
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function getNseMarketData(token, dataType = null, force = false, index = null) {
  const path = dataType ? `/nse/market-data/${dataType}` : '/nse/market-data';
  const params = new URLSearchParams();
  if (force) params.set('force', 'true');
  if (index) params.set('index', index);
  const qs = params.toString();
  const res = await authFetch(baseUrl(path + (qs ? `?${qs}` : '')), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function getNseHistory(token, dataType, days = 10) {
  const res = await authFetch(baseUrl(`/nse/history/${dataType}?days=${days}`), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function postNseSnapshot(token) {
  const res = await authFetch(baseUrl('/nse/snapshot'), {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function resolveNseInstrument(token, symbol) {
  const params = new URLSearchParams({ symbol });
  const res = await authFetch(baseUrl(`/nse/instrument?${params.toString()}`), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function getScannerResults(token, { limit = 200, passesOnly = false } = {}) {
  const params = new URLSearchParams();
  params.set('limit', String(limit));
  if (passesOnly) params.set('passes_only', 'true');
  const res = await authFetch(baseUrl(`/scanner/results?${params.toString()}`), {
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}

export async function runScanner(token, { maxSymbols = null, workers = null } = {}) {
  const params = new URLSearchParams();
  if (maxSymbols) params.set('max_symbols', String(maxSymbols));
  if (workers) params.set('workers', String(workers));
  const qs = params.toString();
  const res = await authFetch(baseUrl('/scanner/run' + (qs ? `?${qs}` : '')), {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` }
  });
  if (!res.ok) {
    const text = await res.text();
    try { const j = JSON.parse(text); throw new Error(j.detail || text); } catch { throw new Error(text); }
  }
  return res.json();
}
