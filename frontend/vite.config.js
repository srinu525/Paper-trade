import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: '0.0.0.0',
    // Allow the ngrok public hostname and localhosts explicitly so the dev server
    // will accept proxied requests from the tunnel. If you add other tunnel
    // hostnames, add them here or replace with 'all' for broad local-dev usage.
    // Note: use explicit hosts in case your Vite version doesn't accept 'all'.
    // Allow all proxied hosts during local development (safe for dev only).
    // If you prefer tighter security, replace with an array of hostnames.
    allowedHosts: ['all','.ngrok-free.dev', '.ngrok.io', 'localhost'],
    proxy: {
      '/health': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/webhook': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/auth': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/symbols': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/watchlist': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/orders': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/dhan-settings': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      // Additional API endpoints used by the frontend that should be proxied
      '/save-form-data': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/get-form-data': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/manual-order': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/save-algo-config': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/get-algo-config': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/order-list': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/cancel-order': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/reconnect-stream': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/download-symbols': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/refresh-symbols': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/trading-mode': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/ohlc': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/preferences': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/positions': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/holdings': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '^/trades': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
        rewrite: (path) => path,
      },
      '/portfolio': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/ltp': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/refresh-session': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/reset': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/nse': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
      },
      '/ws': {
        target: 'http://localhost:5000',
        changeOrigin: true,
        secure: false,
        ws: true,
      }
    }
  }
})
