// src/components/SymbolSearch.jsx
import React, { useEffect, useRef, useState } from 'react'
import { useToast } from './Toast.jsx'
import { buildWebSocketUrl } from '../lib/AuthClient.js'
// Note: WebSocketContext doesn't exist, using direct WebSocket connection
// import { useWebSocket } from './WebSocketContext.jsx'


function useDebounce (value, delay=300) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return v
}

export default function SymbolSearch ({ backend, onAddOne, disabled }) {
  const { show } = useToast()

  const [q, setQ] = useState('')
  const [kind, setKind] = useState('equity')
  const [exch, setExch] = useState('NSE')
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(false)
  const [symbolsReady, setSymbolsReady] = useState(false)
  const [downloadProgress, setDownloadProgress] = useState(null)
  const [isDownloading, setIsDownloading] = useState(false)
  const [ws, setWs] = useState(null)
  const [step, setStep] = useState('search')
  const [selectedName, setSelectedName] = useState('')
  const [selectedExpiry, setSelectedExpiry] = useState('')
  const [selectedStrike, setSelectedStrike] = useState('')
  const [availableExpiries, setAvailableExpiries] = useState([])
  const [availableStrikes, setAvailableStrikes] = useState([])
  const [filteredRows, setFilteredRows] = useState([])
  const searchRequestId = useRef(0)

  useEffect(() => {
    async function checkSymbols() {
      try {
        // Try health endpoint first. Build path safely to support relative backend.
        const base = backend || '';
        const healthPath = `${base.replace(/\/+$/, '')}/health`;
        const res = await fetch(healthPath);
        // Some proxies may return HTML for unknown paths (index.html). If so,
        // parsing JSON will fail and we'll fall back to a lightweight symbols
        // query to detect availability.
        const contentType = res.headers.get('content-type') || '';
        if (res.ok && contentType.includes('application/json')) {
          const data = await res.json();
          setSymbolsReady(Boolean(data.exists));
        } else {
          // Fallback: try a tiny symbols query to see if symbol index exists
          const params = new URLSearchParams({ q: 'a', kind: 'equity', exch: 'NSE', limit: '10000' });
          const symbolsPath = `${base.replace(/\/+$/, '')}/symbols`.replace(/^\/+/, '/');
          try {
            const sr = await fetch(`${symbolsPath}?${params.toString()}`);
            if (sr.ok && sr.headers.get('content-type')?.includes('application/json')) {
              const sd = await sr.json();
              setSymbolsReady(Array.isArray(sd.items) && sd.items.length > 0);
            } else {
              setSymbolsReady(false);
            }
          } catch (err) {
            setSymbolsReady(false);
          }
        }
      } catch (e) {
        // If health fetch throws, try the symbols fallback as above
        try {
          const base = backend || '';
          const params = new URLSearchParams({ q: 'a', kind: 'equity', exch: 'NSE', limit: '10000' });
          const symbolsPath = `${base.replace(/\/+$/, '')}/symbols`.replace(/^\/+/, '/');
          const sr = await fetch(`${symbolsPath}?${params.toString()}`);
          if (sr.ok && sr.headers.get('content-type')?.includes('application/json')) {
            const sd = await sr.json();
            setSymbolsReady(Array.isArray(sd.items) && sd.items.length > 0);
          } else {
            setSymbolsReady(false);
          }
        } catch (err) {
          setSymbolsReady(false);
        }
      }
    }
    checkSymbols()
  }, [backend])

  useEffect(() => {
    if (kind === 'equity') setExch('NSE')
    else setExch('NFO')
    setRows([])
    setStep('search')
    setSelectedName('')
    setSelectedExpiry('')
    setSelectedStrike('')
    setAvailableExpiries([])
    setAvailableStrikes([])
    setFilteredRows([])
  }, [kind])

  // Setup WebSocket connection for progress updates
  useEffect(() => {
    // Build WebSocket URL that respects BACKEND_BASE and handles public tunnel URLs
    let wsUrl
    try {
      const token = localStorage.getItem('auth_token_v1')
      wsUrl = buildWebSocketUrl('ws/ltp')
      if (token) {
        const sep = wsUrl.includes('?') ? '&' : '?'
        wsUrl = `${wsUrl}${sep}token=${encodeURIComponent(token)}`
      }
    } catch (e) {
      console.error('Failed to build WebSocket URL:', e)
      return
    }
    
    const websocket = new WebSocket(wsUrl)
    setWs(websocket)

    websocket.onopen = () => {
      console.log('WebSocket connected for progress updates')
    }

    websocket.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data)
        if (data.type === 'download_progress') {
          if (data.status === 'started') {
            setIsDownloading(true)
            setDownloadProgress(0)
          } else if (data.status === 'downloading') {
            setDownloadProgress(data.progress)
          } else if (data.status === 'completed') {
            setIsDownloading(false)
            setDownloadProgress(100)
            setSymbolsReady(true)
            show("Symbols downloaded successfully", "success")
            setTimeout(() => setDownloadProgress(null), 2000)
          } else if (data.status === 'failed') {
            setIsDownloading(false)
            setDownloadProgress(null)
            show(`Download failed: ${data.error}`, "error")
          }
        }
      } catch (e) {
        console.error('Error parsing WebSocket message:', e)
      }
    }

    websocket.onerror = (error) => {
      console.error('WebSocket error:', error)
    }

    websocket.onclose = () => {
      console.log('WebSocket closed')
    }

    return () => {
      websocket.close()
    }
  }, [show])

  const dq = useDebounce(q, 300)
  const qmin = (dq || '').trim().length

  async function fetchRows (query, k, e, signal) {
    const requestId = ++searchRequestId.current
    if ((query || '').trim().length < 2) {
      setLoading(false)
      setRows([])
      setStep('search')
      setSelectedName('')
      setSelectedExpiry('')
      setSelectedStrike('')
      setAvailableExpiries([])
      setAvailableStrikes([])
      setFilteredRows([])
      return
    }
    setLoading(true)
    try {
      // backend may be an absolute URL or a relative path ("" or "/").
      // Avoid using the URL constructor with a relative input which throws.
      const base = backend || '';
      const path = `${base.replace(/\/+$/, '')}/symbols`.replace(/^\/+/, '/');
      const params = new URLSearchParams({ q: query, kind: k, exch: e, limit: '10000' });
      const res = await fetch(`${path}?${params.toString()}`, { signal })
      if (!res.ok) throw new Error(`Symbol search failed (${res.status})`)
      const data = await res.json()
      const items = Array.isArray(data.items) ? data.items : []
      if (requestId !== searchRequestId.current) return
      setRows(items)

      // Reset step and selection state when new search results arrive
      setStep('search')
      setSelectedName('')
      setSelectedExpiry('')
      setSelectedStrike('')
      setAvailableExpiries([])
      setAvailableStrikes([])

      if (k === 'futures' || k === 'options') {
        // Extract unique names for step 1
        const names = [...new Set(items.map(item => item.name).filter(Boolean))]
        setFilteredRows(names.map(name => ({ name, count: items.filter(item => item.name === name).length })))
      } else {
        setFilteredRows([])
      }
    } catch (e) {
      if (e.name === 'AbortError' || requestId !== searchRequestId.current) return
      console.error(e)
      setRows([])
      setFilteredRows([])
      setStep('search')
      setSelectedName('')
      setSelectedExpiry('')
      setSelectedStrike('')
      setAvailableExpiries([])
      setAvailableStrikes([])
    } finally {
      if (requestId === searchRequestId.current) setLoading(false)
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    fetchRows(dq, kind, exch, controller.signal)
    return () => {
      controller.abort()
      searchRequestId.current += 1
    }
  }, [dq, kind, exch])

  async function downloadSymbols() {
    if (isDownloading) return // Prevent multiple downloads
    try {
      setIsDownloading(true)
      const res = await fetch(`${backend}/download-symbols`, { method: 'POST' })
      if (!res.ok) {
        setIsDownloading(false)
        show("Failed to download symbols", "error")
      }
      // Progress will be handled by WebSocket messages
    } catch (e) {
      setIsDownloading(false)
      show("Failed to download symbols", "error")
    }
  }

  function handlePick (item) {
    if (onAddOne) onAddOne(item)
  }

  function handleNameSelect (name) {
    setSelectedName(name)
    setStep('expiry')
    const nameRows = rows.filter(item => item.name === name)
    const expiries = [...new Set(nameRows.map(item => item.expiry).filter(Boolean))].sort((a, b) => {
      // Parse expiry dates (format: DDMMMYYYY) and sort chronologically
      const parseDate = (dateStr) => {
        const match = dateStr.match(/^(\d{1,2})([A-Z]{3})(\d{4})$/);
        if (!match) return new Date(0);
        const [, day, month, year] = match;
        const monthMap = { JAN: 0, FEB: 1, MAR: 2, APR: 3, MAY: 4, JUN: 5, JUL: 6, AUG: 7, SEP: 8, OCT: 9, NOV: 10, DEC: 11 };
        return new Date(parseInt(year), monthMap[month], parseInt(day));
      };
      return parseDate(a) - parseDate(b);
    })
    setAvailableExpiries(expiries)
    setFilteredRows(expiries.map(expiry => ({ expiry, count: nameRows.filter(item => item.expiry === expiry).length })))
  }

  function handleExpirySelect (expiry) {
    setSelectedExpiry(expiry)
    if (kind === 'futures') {
      setStep('strike')
      const expiryRows = rows.filter(item => item.name === selectedName && item.expiry === expiry && (item.instrumenttype === 'FUTIDX' || item.instrumenttype === 'FUTSTK'))
      const instruments = [...expiryRows].sort((a, b) => String(a.symbol).localeCompare(String(b.symbol)))
      setAvailableStrikes([])
      setFilteredRows(instruments.map(instrument => ({ instrument })))
    } else if (kind === 'options') {
      setStep('strike')
      const expiryRows = rows.filter(item => item.name === selectedName && item.expiry === expiry)
      const strikes = [...new Set(expiryRows.map(item => item.strike).filter(Boolean))].sort((a, b) => parseFloat(a) - parseFloat(b))
      setAvailableStrikes(strikes)
      setFilteredRows(strikes.map(strike => ({
        strike,
        ce: expiryRows.find(item => item.strike === strike && item.symbol.includes('CE')),
        pe: expiryRows.find(item => item.strike === strike && item.symbol.includes('PE'))
      })))
    }
  }

  function handleStrikeSelect (strike, type) {
    const instrument = rows.find(item => item.name === selectedName && item.expiry === selectedExpiry && item.strike === strike && item.symbol.includes(type))
    if (instrument) {
      handlePick(instrument)
    }
  }

  function formatStrike(strike) {
    const n = parseFloat(strike);
    return Number.isFinite(n) ? (n / 100).toFixed(2).replace(/\.00$/, '') : strike;
  }

  function goBack () {
    if (step === 'expiry') {
      setStep('search')
      setSelectedName('')
      setSelectedExpiry('')
      setAvailableExpiries([])
      const names = [...new Set(rows.map(item => item.name).filter(Boolean))]
      setFilteredRows(names.map(name => ({ name, count: rows.filter(item => item.name === name).length })))
    } else if (step === 'strike') {
      setStep('expiry')
      setSelectedStrike('')
      setAvailableStrikes([])
      const nameRows = rows.filter(item => item.name === selectedName)
      const expiries = [...new Set(nameRows.map(item => item.expiry).filter(Boolean))].sort()
      setFilteredRows(expiries.map(expiry => ({ expiry, count: nameRows.filter(item => item.expiry === expiry).length })))
    }
  }

  return (
    <div className="symbol-search">
      <fieldset disabled={disabled}>
      <div className="controls">
        <div className="group">
          <label>Product</label>
          <div className="radio">
            <label><input type="radio" name="k" checked={kind==='equity'} onChange={() => setKind('equity')} /> Equity</label>
            <label><input type="radio" name="k" checked={kind==='futures'} onChange={() => setKind('futures')} /> Futures</label>
            <label><input type="radio" name="k" checked={kind==='options'} onChange={() => setKind('options')} /> Options</label>
          </div>
        </div>

        <div className="group">
          <label>Exchange</label>
          <div className="radio">
            {kind === 'equity' ? (
              <>
                <label><input type="radio" name="e" checked={exch==='NSE'} onChange={() => setExch('NSE')} /> NSE</label>
                <label><input type="radio" name="e" checked={exch==='BSE'} onChange={() => setExch('BSE')} /> BSE</label>
              </>
            ) : (
              <>
                <label><input type="radio" name="e" checked={exch==='NFO'} onChange={() => setExch('NFO')} /> NFO</label>
                <label><input type="radio" name="e" checked={exch==='BFO'} onChange={() => setExch('BFO')} /> BFO</label>
              </>
            )}
          </div>
        </div>

        <div className="group">
          <label>Search</label>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <div className="symbol-status" title={symbolsReady ? 'Symbols ready' : 'Symbols not available'}>
              {symbolsReady ? '🟢' : '🔴'}
            </div>
            <div style={{ position: 'relative', flex: 1 }}>
              <input
                autoFocus
                type="text"
                placeholder="type at least 2 characters…"
                value={q}
                onChange={e => setQ(e.target.value)}
                style={{ width: '100%', paddingRight: q ? '30px' : '8px' }}
              />
              {q && (
                <button
                  className="clear-btn"
                  onClick={() => setQ('')}
                  title="Clear search"
                  aria-label="Clear search"
                  style={{
                    position: 'absolute',
                    right: '8px',
                    top: '50%',
                    transform: 'translateY(-50%)',
                    background: 'none',
                    border: 'none',
                    cursor: 'pointer',
                    padding: '2px',
                    color: 'var(--muted)',
                    fontSize: '16px',
                    lineHeight: 1,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center'
                  }}
                >
                  ✕
                </button>
              )}
            </div>
            <button
              className="icon-btn"
              title={isDownloading ? `Downloading... ${downloadProgress || 0}%` : "Download latest instruments"}
              onClick={downloadSymbols}
              disabled={isDownloading}
              aria-label="Download latest instruments"
              style={{padding: '4px', position: 'relative'}}
            >
              {isDownloading ? (
                <div style={{ position: 'relative', width: '20px', height: '20px' }}>
                  <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z"/>
                  </svg>
                  {downloadProgress !== null && (
                    <div style={{
                      position: 'absolute',
                      top: 0,
                      left: 0,
                      width: '100%',
                      height: '100%',
                      borderRadius: '50%',
                      background: `conic-gradient(var(--accent) ${downloadProgress * 3.6}deg, transparent 0deg)`,
                      mask: 'radial-gradient(farthest-side, transparent calc(100% - 2px), black calc(100% - 2px))',
                      WebkitMask: 'radial-gradient(farthest-side, transparent calc(100% - 2px), black calc(100% - 2px))'
                    }} />
                  )}
                </div>
              ) : (
                <svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" fill="currentColor" viewBox="0 0 24 24" aria-hidden="true">
                  <path d="M19 9h-4V3H9v6H5l7 7 7-7zM5 18v2h14v-2H5z"/>
                </svg>
              )}
            </button>
          </div>
          {downloadProgress !== null && !isDownloading && downloadProgress < 100 && (
            <div style={{ marginTop: '4px', fontSize: '12px', color: 'var(--muted)' }}>
              Download failed
            </div>
          )}
        </div>


      </div>
      </fieldset>

      {qmin >= 2 && (
        <div className="scroll-list">
          {loading && <div className="muted">Searching…</div>}
          {!loading && rows.length === 0 && <div className="muted">No results</div>}
          {!loading && rows.length > 0 && (
            <>
              {kind === 'equity' && (
                <ul>
                  {rows.map(r => (
                    <li
                      key={`${r.token}-${r.exch_seg}`}
                      className="clickable"
                      title="Click to add to watchlist"
                      onClick={() => handlePick(r)}
                    >
                      <code>{r.symbol}</code> - {r.name}
                    </li>
                  ))}
                </ul>
              )}
              {(kind === 'futures' || kind === 'options') && step === 'search' && (
                <div>
                  <div className="step-header">
                    <h4>Select Underlying Asset</h4>
                  </div>
                  <ul>
                    {filteredRows.map(item => (
                      <li
                        key={item.name}
                        className="clickable"
                        title={`Click to select ${item.name}`}
                        onClick={() => handleNameSelect(item.name)}
                      >
                        <code>{item.name}</code> ({item.count} instruments)
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {(kind === 'futures' || kind === 'options') && step === 'expiry' && (
                <div>
                  <div className="step-header">
                    <h4>Select Expiry for {selectedName}</h4>
                    <button className="btn btn-small" onClick={goBack}>Back</button>
                  </div>
                  <ul>
                    {filteredRows.map(item => (
                      <li
                        key={item.expiry}
                        className="clickable"
                        title={`Click to select expiry ${item.expiry}`}
                        onClick={() => handleExpirySelect(item.expiry)}
                      >
                        <code>{item.expiry}</code> ({item.count} instruments)
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {(kind === 'futures' || kind === 'options') && step === 'strike' && (
                <div>
                  <div className="step-header">
                    <h4>{kind === 'futures' ? `Select Future for ${selectedName} - ${selectedExpiry}` : `Select Strike for ${selectedName} - ${selectedExpiry}`}</h4>
                    <button className="btn btn-small" onClick={goBack}>Back</button>
                  </div>
                  <ul style={{ display: 'grid', gap: '6px' }}>
                    {filteredRows.map(item => (
                      kind === 'futures' ? (
                        <li
                          key={`${item.instrument.token}-${item.instrument.exch_seg}`}
                          className="clickable"
                          onClick={() => handlePick(item.instrument)}
                        >
                          <code>{item.instrument.symbol}</code>
                        </li>
                      ) : (
                        <li key={item.strike} className="strike-row" style={{ display: 'grid', gridTemplateColumns: '56px 1fr 56px', alignItems: 'center', gap: '8px' }}>
                          <div>
                            {item.ce && (
                              <button
                                className="btn btn-small"
                                onClick={() => handleStrikeSelect(item.strike, 'CE')}
                                style={{ background: 'rgba(34,197,94,0.18)', color: '#4ade80', border: '1px solid rgba(34,197,94,0.35)', width: '100%' }}
                              >
                                CE
                              </button>
                            )}
                          </div>
                          <code style={{ textAlign: 'center', fontSize: '15px', fontWeight: 700 }}>{formatStrike(item.strike)}</code>
                          <div>
                            {item.pe && (
                              <button
                                className="btn btn-small"
                                onClick={() => handleStrikeSelect(item.strike, 'PE')}
                                style={{ background: 'rgba(239,68,68,0.18)', color: '#f87171', border: '1px solid rgba(239,68,68,0.35)', width: '100%' }}
                              >
                                PE
                              </button>
                            )}
                          </div>
                        </li>
                      )
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}
