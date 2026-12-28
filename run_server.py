"""
Golden Hour+ Root Server Launcher
Runs the resilient backend server from repository root.
"""
import os
import sys

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.join(_CURRENT_DIR, "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

os.chdir(_BACKEND_DIR)

from run_server import run_server

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Golden Hour+ Backend Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port)

