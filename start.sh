#!/bin/bash
# ──────────────────────────────────────────────
#  Nexus Strategy Concierge — Quick Start
#  Fedora Linux
# ──────────────────────────────────────────────

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo ""
echo "  ██╗   ██╗███████╗██╗  ██╗██╗   ██╗███████╗"
echo "  ████╗ ██║██╔════╝╚██╗██╔╝██║   ██║██╔════╝"
echo "  ██╔██╗██║█████╗   ╚███╔╝ ██║   ██║███████╗"
echo "  ██║╚████║██╔══╝   ██╔██╗ ██║   ██║╚════██║"
echo "  ██║ ╚███║███████╗██╔╝██╗╚██████╔╝███████║"
echo "  ╚═╝  ╚══╝╚══════╝╚═╝  ╚═╝╚═════╝ ╚══════╝"
echo "          S T R A T E G Y — Concierge v2"
echo ""

echo "[1/3] Installing Python deps..."
cd "$ROOT/backend"
pip install -r requirements.txt --break-system-packages -q

echo "[2/3] Starting Flask backend on :5000..."
python app.py &
BACKEND_PID=$!
sleep 2

echo "[3/3] Installing Node deps & starting React on :3000..."
cd "$ROOT/frontend"
npm install --silent
npm start &
FRONTEND_PID=$!

echo ""
echo "  ✓ Backend  →  http://localhost:5000"
echo "  ✓ Frontend →  http://localhost:3000"
echo ""
echo "  Press Ctrl+C to stop both servers."
echo ""

trap "echo ''; echo 'Shutting down...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT
wait
