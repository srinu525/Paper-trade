import React, { useState } from 'react';
import { login, register } from "../lib/AuthClient.js";

export default function AuthGate({ onLogin }) {
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setMsg('');
    console.log('[AuthGate] Attempting', mode, 'for email:', email);
    try {
      const fn = mode === 'login' ? login : register;
      const data = await fn(email, password);
      console.log('[AuthGate] Auth successful, token received:', data.access_token ? 'yes' : 'no');
      if (!data.access_token) {
        throw new Error('No access token received from server');
      }
      onLogin?.(data.access_token, email);
      console.log('[AuthGate] onLogin callback called');
    } catch (err) {
      console.error('Auth error:', err);
      let errorMsg = 'Auth failed';
      if (err.message) {
        // Extract meaningful error from response
        try {
          const errorText = err.message;
          if (errorText.includes('Incorrect email or password')) {
            errorMsg = 'Incorrect email or password';
          } else if (errorText.includes('already registered')) {
            errorMsg = 'Email already registered';
          } else if (errorText.includes('Password too short')) {
            errorMsg = 'Password must be at least 6 characters';
          } else if (errorText.includes('Failed to fetch') || errorText.includes('NetworkError')) {
            errorMsg = 'Cannot connect to server. Check your network connection.';
          } else {
            errorMsg = errorText.length < 100 ? errorText : 'Authentication failed';
          }
        } catch (e) {
          console.error('Error parsing error message:', e);
        }
      }
      setMsg(errorMsg);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-wrap">
      <h2 style={{marginTop:0}}>{mode === 'login' ? 'Sign in' : 'Create account'}</h2>
      <form onSubmit={submit}>
        <div className="group">
          <label>Email</label>
          <input type="email" value={email} onChange={e=>setEmail(e.target.value)} required/>
        </div>
        <div className="group">
          <label>Password</label>
          <input type="password" value={password} onChange={e=>setPassword(e.target.value)} minLength={6} required/>
        </div>
        <div className="row" style={{gap:8}}>
          <button className="btn" disabled={busy} type="submit">
            {busy ? '...' : (mode === 'login' ? 'Sign in' : 'Register')}
          </button>
          <button type="button" className="btn secondary" onClick={()=>setMode(mode === 'login' ? 'register' : 'login')}>
            {mode === 'login' ? 'Create account' : 'Have an account? Sign in'}
          </button>
        </div>
        {msg && <div className="notice" style={{marginTop:10}}>{msg}</div>}
      </form>
    </div>
  );
}
