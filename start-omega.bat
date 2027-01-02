@echo off
REM OMEGA AI bridge launcher for Windows (double-click to run)
REM Serves dashboard + API on http://127.0.0.1:8471/
REM Free model keys (optional, demo mode works without): set ONE of
REM   OPENROUTER_API_KEY / GEMINI_API_KEY / GROQ_API_KEY
REM in your environment (setx) before launching. Never paste keys in chat.
cd /d %~dp0
python --version >nul 2>&1
if errorlevel 1 (
  echo Python is not installed. Install Python 3.10+ from https://www.python.org/downloads/
  echo then run this file again. The Windows desktop agent is in windows-agent\start-agent.bat
  pause
  exit /b 1
)
if defined OPENROUTER_API_KEY echo Provider: OpenRouter key detected ^(live mode available^)
if defined GEMINI_API_KEY echo Provider: Gemini key detected ^(live mode available^)
if defined GROQ_API_KEY echo Provider: Groq key detected ^(live mode available^)
if not defined OPENROUTER_API_KEY if not defined GEMINI_API_KEY if not defined GROQ_API_KEY echo No model key detected - demo mode only ^(see PROVIDERS.md for a free key^)
echo Starting OMEGA bridge on http://127.0.0.1:8471/  (Ctrl+C to stop)
python bridge\omega_bridge.py
pause
