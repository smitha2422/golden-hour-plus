"""
Golden Hour+ Port Guard & Socket Safety Utility
Prevents Windows [Errno 10048] (WSAEADDRINUSE) by automatically freeing
port 8000 from conflicting background processes before FastAPI/Uvicorn binds.
"""

import os
import sys
import time
import subprocess
import signal
from typing import List, Set


def get_current_process_family() -> Set[int]:
    """Returns a set containing current PID and its parent PID to prevent self-termination."""
    pids = {os.getpid()}
    try:
        ppid = os.getppid()
        if ppid > 0:
            pids.add(ppid)
    except Exception:
        pass
    return pids


def find_pids_on_port(port: int = 8000) -> List[int]:
    """
    Finds all process IDs holding or listening on the specified TCP port.
    Uses netstat and PowerShell for maximum reliability on Windows.
    """
    protected_pids = get_current_process_family()
    found_pids: Set[int] = set()

    # Method 1: netstat -ano -p tcp
    try:
        proc = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"],
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        port_suffix = f":{port}"
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split()
            if len(parts) >= 5 and parts[0].upper() == "TCP":
                local_addr = parts[1]
                state = parts[3].upper()
                pid_str = parts[-1]
                if local_addr.endswith(port_suffix) and state == "LISTENING":
                    try:
                        pid = int(pid_str)
                        if pid > 0 and pid not in protected_pids:
                            found_pids.add(pid)
                    except ValueError:
                        pass
    except Exception:
        pass

    # Method 2: PowerShell Get-NetTCPConnection (if available on Windows)
    if os.name == "nt":
        try:
            ps_cmd = f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique"
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            for line in proc.stdout.splitlines():
                line = line.strip()
                if line.isdigit():
                    pid = int(line)
                    if pid > 0 and pid not in protected_pids:
                        found_pids.add(pid)
        except Exception:
            pass

    return sorted(list(found_pids))


def terminate_pid(pid: int) -> bool:
    """Force-terminates a process and its child tree."""
    if pid <= 0 or pid in get_current_process_family():
        return False

    success = False
    if os.name == "nt":
        try:
            res = subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(pid)],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0:
                success = True
        except Exception:
            pass

    if not success and os.name == "nt":
        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if res.returncode == 0:
                success = True
        except Exception:
            pass

    if not success:
        try:
            os.kill(pid, signal.SIGTERM)
            success = True
        except Exception:
            pass

    return success


def is_port_in_use(port: int = 8000) -> bool:
    """Returns True if the port is currently occupied by any process."""
    return len(find_pids_on_port(port)) > 0


def free_port(port: int = 8000, max_wait_sec: float = 2.0) -> bool:
    """
    Checks if port is occupied by another process. If so, terminates that process
    and waits until the OS socket is completely released.
    """
    conflicting_pids = find_pids_on_port(port)
    if not conflicting_pids:
        return True

    print(f"\n[Port Guard] ⚠️ Port {port} is occupied by process(es): {conflicting_pids}.")
    print(f"[Port Guard] Terminating conflicting process to prevent [Errno 10048]...")

    for pid in conflicting_pids:
        terminate_pid(pid)

    # Wait for the OS to release the socket (retry kill once if still held)
    start_time = time.time()
    retried = False
    while time.time() - start_time < max_wait_sec + 2.0:
        time.sleep(0.25)
        remaining = find_pids_on_port(port)
        if not remaining:
            print(f"[Port Guard] Successfully freed port {port}. Ready for server bind.\n")
            return True
        if not retried and (time.time() - start_time >= 1.5):
            retried = True
            for pid in remaining:
                terminate_pid(pid)

    remaining = find_pids_on_port(port)
    print(f"[Port Guard] Port {port} still occupied by PID(s): {remaining} (close that window or run as Administrator).\n")
    return len(remaining) == 0


def ensure_port_available(port: int = 8000) -> None:
    """
    Runs automatically on server startup. Detects if the current process is running
    as a server (via Uvicorn, direct execution, or command-line args) and clears port 8000.
    """
    if os.environ.get("GOLDEN_HOUR_SKIP_PORT_GUARD") == "1":
        return

    # Check if running unit tests / pytest
    if "pytest" in sys.modules:
        return
    for arg in sys.argv:
        if "test" in arg.lower() and not "test_care_flow" in arg.lower():
            # If running a pytest or unittest runner, do not auto-kill
            if "test_" in arg.lower() or arg.endswith(".py"):
                return

    # Detect if we are starting a server
    is_server_context = False

    if "uvicorn" in sys.modules:
        is_server_context = True

    for arg in sys.argv:
        arg_lower = arg.lower()
        if "uvicorn" in arg_lower or "main:app" in arg_lower or "run_server" in arg_lower:
            is_server_context = True
            break

    if os.environ.get("RUN_SERVER") == "1":
        is_server_context = True

    if is_server_context:
        free_port(port=port)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Golden Hour+ Port Guard")
    parser.add_argument("--port", type=int, default=8000, help="Port to free (default: 8000)")
    args = parser.parse_args()

    print(f"[Port Guard] Checking port {args.port}...")
    free_port(args.port)

