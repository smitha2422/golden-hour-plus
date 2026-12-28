"""
Golden Hour+ Root Server Entrypoint
Allows running `python -m uvicorn main:app --host 0.0.0.0 --port 8000`
or simply `python main.py` directly from the repository root directory.
"""
import os
import sys
import importlib.util

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.chdir(BACKEND_DIR)

# Clear port 8000 if running as server
try:
    from port_guard import ensure_port_available
    ensure_port_available(port=8000)
except Exception:
    pass

spec = importlib.util.spec_from_file_location("backend_main", os.path.join(BACKEND_DIR, "main.py"))
backend_main = importlib.util.module_from_spec(spec)
sys.modules["backend_main"] = backend_main
spec.loader.exec_module(backend_main)

app = backend_main.app

if __name__ == "__main__":
    from run_server import run_server
    run_server(host="0.0.0.0", port=8000)
