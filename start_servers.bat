@echo off
echo ========================================
echo   Football Betting Analyzer - Startup
echo ========================================
echo.

echo Starting Flask (Port 5000)...
start "Flask App" cmd /k "cd /d %~dp0 && python flask_app.py"

echo Starting Streamlit (Port 8501)...
start "Streamlit App" cmd /k "cd /d %~dp0 && streamlit run app.py"

echo.
echo ========================================
echo   Both servers are starting...
echo ========================================
echo.
echo   Flask:     http://127.0.0.1:5000
echo   Streamlit: http://localhost:8501
echo.
echo   Press any key to open both in browser...
pause

start http://127.0.0.1:5000
start http://localhost:8501

echo.
echo Servers are running in separate windows.
echo Close those windows to stop the servers.
pause
