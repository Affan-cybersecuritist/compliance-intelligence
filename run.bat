@echo off
cd /d "%~dp0"

echo Checking Ollama...
curl -s -o nul -w "" http://localhost:11434/api/tags >nul 2>&1
if %errorlevel% neq 0 (
    echo Ollama not running. Starting it...
    start "" /min ollama serve
    timeout /t 3 /nobreak >nul
)

curl -s http://localhost:11434/api/tags | findstr /i "llama3.2" >nul
if %errorlevel% neq 0 (
    echo.
    echo WARNING: llama3.2 model not found. Pulling it now ^(this may take a few minutes^)...
    ollama pull llama3.2
)

echo Ollama is ready.
echo.

curl -s -o nul http://localhost:8000/ >nul 2>&1
if %errorlevel% equ 0 (
    echo A server is already running on port 8000 - opening it instead of starting a new one.
    start "" http://localhost:8000/ui
    goto :end
)

echo Starting Compliance Intelligence server in its own window...
start "Compliance Intelligence Server" cmd /k "uvicorn app.main:app --reload --port 8000"

echo Waiting for the server to actually be ready before opening the browser...
:waitloop
timeout /t 1 /nobreak >nul
curl -s -o nul http://localhost:8000/ >nul 2>&1
if %errorlevel% neq 0 goto waitloop

echo Server is ready.
start "" http://localhost:8000/ui

:end
echo.
echo Done. The server runs in the "Compliance Intelligence Server" window -
echo close THAT window to stop it (closing this one won't).
pause
