@echo off
echo Starting CAD2BIM Backend and Frontend Servers...
start "CAD2BIM Backend" cmd /k "cd /d %~dp0backend && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000"
start "CAD2BIM Frontend" cmd /k "cd /d %~dp0frontend && npm run dev"
timeout /t 3 /nobreak
start http://localhost:5173/
echo CAD2BIM is running! Browser opened to http://localhost:5173/
