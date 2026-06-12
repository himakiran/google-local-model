import os
import subprocess
import time
import requests

CHROME_CANARY = "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary"
DEBUG_PORT = 9222
USER_DATA_DIR = "/tmp/chrome_canary_dev"


def _is_ready() -> bool:
    try:
        r = requests.get(f"http://localhost:{DEBUG_PORT}/json", timeout=1)
        return r.status_code == 200
    except Exception:
        return False


def ensure_chrome_running() -> None:
    """Launch Chrome Canary with remote-debug flags if it is not already running."""
    if _is_ready():
        print(f"Chrome Canary already running on port {DEBUG_PORT}")
        print("\n  Open http://localhost:8000 in any browser to start chatting.\n")
        return

    if not os.path.exists(CHROME_CANARY):
        raise RuntimeError(
            f"Chrome Canary not found at:\n  {CHROME_CANARY}\n"
            "Install it from https://www.google.com/chrome/canary/"
        )

    print("Launching Chrome Canary…")
    subprocess.Popen(
        [
            CHROME_CANARY,
            f"--remote-debugging-port={DEBUG_PORT}",
            f"--remote-allow-origins=http://localhost:{DEBUG_PORT}",
            f"--user-data-dir={USER_DATA_DIR}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    for i in range(15):
        time.sleep(1)
        if _is_ready():
            print(f"Chrome Canary ready after {i + 1}s")
            print("\n  Open http://localhost:8000 in any browser to start chatting.\n")
            return

    raise RuntimeError(
        "Chrome Canary launched but debug port not ready after 15 seconds.\n"
        "Ensure the #prompt-api-for-gemini-nano flag is enabled in chrome://flags."
    )
