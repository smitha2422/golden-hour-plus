"""
Golden Hour+ Root Port Guard Proxy
"""
import os
import sys

_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.join(_CURRENT_DIR, "backend")
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from port_guard import *

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Golden Hour+ Port Guard")
    parser.add_argument("--port", type=int, default=8000, help="Port to free (default: 8000)")
    args = parser.parse_args()

    print(f"[Port Guard] Checking port {args.port}...")
    free_port(args.port)

