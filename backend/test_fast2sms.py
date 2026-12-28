import os
import requests
from dotenv import dotenv_values

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(BACKEND_DIR)

# Check root .env, backend/.env, and accidental .env.txt from Notepad
CANDIDATE_ENV_FILES = [
    os.path.join(ROOT_DIR, ".env"),
    os.path.join(BACKEND_DIR, ".env"),
    os.path.join(ROOT_DIR, ".env.txt"),
    os.path.join(BACKEND_DIR, ".env.txt"),
]


def _read_env_key(env_path: str, key_name: str) -> str:
    """Safely reads a key from an env file handling UTF-8 BOM, spaces, and quotes."""
    if not os.path.exists(env_path):
        return ""
    for enc in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            vals = dotenv_values(env_path, encoding=enc)
            if not vals:
                continue
            for k, v in vals.items():
                if k and k.strip().lstrip("\ufeff") == key_name:
                    return str(v or "").strip().strip('"').strip("'")
        except Exception:
            continue
    return ""


def find_fast2sms_api_key() -> tuple[str, str]:
    """Returns (api_key, source_label) without printing the secret value."""
    # 1. Check process environment first
    env_val = (os.getenv("FAST2SMS_API_KEY") or "").strip().strip('"').strip("'")
    if env_val:
        return env_val, "process environment"

    # 2. Check candidate .env files
    for path in CANDIDATE_ENV_FILES:
        exists = os.path.exists(path)
        val = _read_env_key(path, "FAST2SMS_API_KEY") if exists else ""
        if exists:
            rel = os.path.relpath(path, ROOT_DIR)
            print(f"Checked {rel}: exists=True, FAST2SMS_API_KEY non-empty={bool(val)}")
        if val:
            if path.endswith(".env.txt"):
                print(f"NOTE: Found key in {rel}. Please rename it to .env!")
            return val, os.path.relpath(path, ROOT_DIR)

    return "", ""


def main():
    api_key, source = find_fast2sms_api_key()
    if not api_key:
        print("\nERROR: FAST2SMS_API_KEY was not found (or its value after '=' is blank).")
        print("Fix steps:")
        print(f"  1. Open {os.path.join(ROOT_DIR, '.env')}")
        print("  2. Add (with your real Fast2SMS key, no spaces around '='):")
        print("     FAST2SMS_API_KEY=your_actual_key_here")
        print("  3. Save (Ctrl+S) and ensure the filename is .env (not .env.txt).")
        print("  4. Re-run: python backend/test_fast2sms.py")
        raise SystemExit(1)

    print(f"FAST2SMS_API_KEY loaded from: {source} (length={len(api_key)})")

    try:
        response = requests.post(
            "https://www.fast2sms.com/dev/wallet",
            headers={"authorization": api_key},
            timeout=20,
        )
        print("HTTP Status:", response.status_code)
        try:
            print("Wallet response:", response.json())
        except Exception:
            print("Wallet response (text):", response.text[:300])
    except Exception as exc:
        print("Wallet check failed:", exc)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
