@echo off
rem Starts the Dost dashboard. Start Dost itself first (dost.exe or python app\main.py).
cd /d "%~dp0.."
if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe -m streamlit run dashboard\app.py --server.address localhost %*
) else (
    python -m streamlit run dashboard\app.py --server.address localhost %*
)
if errorlevel 1 pause
