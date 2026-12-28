"""
Golden Hour+ Resilient Server Launcher
Starts FastAPI with automatic port-conflict resolution (zero WinError 10048 errors).
Binds to 0.0.0.0:8000 so both PC and Expo mobile phones can connect.
"""

import os
import sys
import time
import socket

# Ensure backend directory is first in sys.path
_CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if _CURRENT_DIR not in sys.path:
    sys.path.insert(0, _CURRENT_DIR)

from port_guard import free_port, is_port_in_use


def get_local_wifi_ip() -> str:
    """Detects local LAN IPv4 address for mobile device connection."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def run_server(host: str = "0.0.0.0", port: int = 8000, max_retries: int = 3):
    import uvicorn

    print("=" * 65)
    print("       GOLDEN HOUR+ BACKEND & CARDIAC TELEMETRY SERVER")
    print("=" * 65)
    
    # 1. Proactively clear any conflicting processes on port 8000
    free_port(port, max_wait_sec=2.5)

    local_ip = get_local_wifi_ip()
    print(f"  • Local PC URL:       http://127.0.0.1:{port}")
    print(f"  • Swagger API Docs:   http://127.0.0.1:{port}/docs")
    print(f"  • Mobile App LAN URL: http://{local_ip}:{port}")
    print(f"  • Binding:            {host}:{port} (Listening on all interfaces)")
    print("=" * 65)
    print("Server starting...\n")

    for attempt in range(1, max_retries + 1):
        try:
            uvicorn.run("main:app", host=host, port=port, log_level="info", reload=False)
            break
        except OSError as e:
            # WinError 10048 (EADDRINUSE) or WinError 10013 (WSAEACCES on Windows port lock/exclusion)
            winerr = getattr(e, "winerror", None)
            errno_val = getattr(e, "errno", None)
            if winerr in (10048, 10013) or errno_val in (10048, 10013, 98, 13):
                print(f"\n[Server Guard] Socket blocked on attempt {attempt}/{max_retries} (error={winerr or errno_val}). Force-clearing port {port}...")
                free_port(port, max_wait_sec=3.0)
                time.sleep(1.0)
                if attempt == max_retries:
                    print(f"[Server Guard] Could not bind {host}:{port} after {max_retries} attempts.")
                    if winerr == 10013:
                        print("  Fix options for Windows WinError 10013:")
                        print("   1. Do NOT use `--reload` with uvicorn; run `.\\start_server.bat` instead.")
                        print(f"   2. Check what holds port {port}:   netstat -ano | findstr :{port}")
                        print("   3. Check Windows reserved ports: netsh interface ipv4 show excludedportrange protocol=tcp")
                        print("   4. Or run on a different port:   python backend\\run_server.py --port 8080")
                    raise
            else:
                raise


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Golden Hour+ Backend Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    args = parser.parse_args()

    run_server(host=args.host, port=args.port)

