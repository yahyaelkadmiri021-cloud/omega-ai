#!/bin/sh
# OMEGA AI one-command start (Linux/macOS). Windows: start-omega.bat
cd "$(dirname "$0")" && exec python3 run.py "$@"
