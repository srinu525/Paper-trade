@echo off
echo ========================================
echo   Ngrok URL Updater
echo ========================================
echo.
echo Current frontend/.env content:
type frontend\.env
echo.
echo ========================================
echo.
set /p NGROK_URL="Enter your ngrok URL (e.g., https://abc123.ngrok-free.app): "

if "%NGROK_URL%"=="" (
    echo Error: URL cannot be empty
    pause
    exit /b 1
)

echo VITE_BACKEND_URL=%NGROK_URL%> frontend\.env

echo.
echo ✓ Updated frontend/.env with: %NGROK_URL%
echo.
echo Next steps:
echo 1. Restart your frontend dev server (npm run dev)
echo 2. Or rebuild: cd frontend ^&^& npm run build
echo 3. Clear browser cache (Ctrl+Shift+R)
echo.
pause
