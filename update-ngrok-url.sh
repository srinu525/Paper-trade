#!/bin/bash

echo "========================================"
echo "   Ngrok URL Updater"
echo "========================================"
echo ""
echo "Current frontend/.env content:"
cat frontend/.env
echo ""
echo "========================================"
echo ""
read -p "Enter your ngrok URL (e.g., https://abc123.ngrok-free.app): " NGROK_URL

if [ -z "$NGROK_URL" ]; then
    echo "Error: URL cannot be empty"
    exit 1
fi

echo "VITE_BACKEND_URL=$NGROK_URL" > frontend/.env

echo ""
echo "✓ Updated frontend/.env with: $NGROK_URL"
echo ""
echo "Next steps:"
echo "1. Restart your frontend dev server (npm run dev)"
echo "2. Or rebuild: cd frontend && npm run build"
echo "3. Clear browser cache (Ctrl+Shift+R)"
echo ""
