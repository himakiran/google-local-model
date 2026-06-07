# Google Gemini Nano — On-Device AI via Chrome

Run **Gemini Nano** entirely on your local machine through Chrome's built-in AI, using Python and the Chrome DevTools Protocol (CDP). No API key, no network calls, no cloud — inference happens on your GPU.

---

## How it works

### Gemini Nano as an edge model

Gemini Nano is Google's smallest Gemini model, purpose-built to run **on-device** rather than in the cloud. Chrome downloads and manages the model weights locally (typically stored under `~/Library/Application Support/Google/Chrome/OptGuideOnDeviceModel/`).

Once loaded, Chrome exposes the model through the **W3C Language Model API** (`window.LanguageModel`) — a JavaScript interface available in the browser's execution context. This project bridges that API to Python using CDP, which lets a Python script send JavaScript to a running Chrome tab and read back the result.

```
Python script
    └── PyChromeDevTools (WebSocket)
            └── Chrome DevTools Protocol
                    └── window.LanguageModel (JS)
                            └── Gemini Nano (on-device, GPU-accelerated)
```

### Why on-device?

| | Cloud AI | On-Device (Gemini Nano) |
|---|---|---|
| Privacy | Data leaves your machine | Stays entirely local |
| Latency | Network round-trip | No network — just your GPU |
| Cost | Per-token billing | Free after download |
| Offline | Requires internet | Works offline |

---

## Requirements

- **macOS** with Apple Silicon (M1/M2/M3) recommended
- **Chrome Canary** (version 131+) — the `window.LanguageModel` API is not available in stable Chrome
- **Python 3.13+**
- **uv** package manager

---

## Quickstart

### 1. Install Chrome Canary

Download from [google.com/chrome/canary](https://www.google.com/chrome/canary/) and install it.

### 2. Clone and install dependencies

```bash
git clone <repo-url>
cd google-local-model
uv sync
```

### 3. Launch Chrome Canary with remote debugging enabled

```bash
/Applications/Google\ Chrome\ Canary.app/Contents/MacOS/Google\ Chrome\ Canary \
  --remote-debugging-port=9222 \
  --remote-allow-origins=http://localhost:9222 \
  --user-data-dir="/tmp/chrome_canary_dev"
```

> The `--user-data-dir` flag starts a fresh isolated profile so debugging does not interfere with your main Chrome session.

### 4. Enable the on-device AI flags (first time only)

In the Chrome Canary window that opens, navigate to `chrome://flags` and enable:

| Flag | Setting |
|------|---------|
| `#prompt-api-for-gemini-nano` | **Enabled** |

Click **Relaunch**. Chrome will restart with the flag active and begin downloading or initializing the Gemini Nano model weights in the background.

> The first run may take **1–3 minutes** while the model initializes on your hardware. Subsequent runs are faster.

### 5. Verify Chrome is reachable

Open `http://localhost:9222/json` in any browser. You should see a JSON list of open tabs — this confirms the debugging bridge is active.

### 6. Run the script

```bash
uv run prompt2.py
```

Expected output:

```
Diagnostics: {"userAgent":"...Chrome/151...","hasWindowLM":true,...}
Gemini Nano is thinking... (first run may take 1-3 min while model initializes)
  ...still thinking (5s elapsed)
  ...still thinking (10s elapsed)

--- AI RESPONSE ---
Chrome is a web browser developed by Google...
```

---

## Project structure

```
.
├── prompt2.py      # Main script — CDP bridge to window.LanguageModel
├── prompt.py       # Legacy script using the old ai.languageModel API (pre-Chrome 131)
├── pyproject.toml  # Project dependencies (PyChromeDevTools)
└── how-to.txt      # Chrome launch command reference
```

---

## Troubleshooting

**`ai is not defined`** — You are on stable Chrome. Only Chrome Canary (v131+) exposes `window.LanguageModel`.

**`socket is already closed`** — The Chrome debug session is not running. Re-run the launch command from step 3.

**`still thinking` loops indefinitely** — The model may still be downloading. Check Chrome's task manager (`Window > Task Manager`) for a "Optimization Guide" process using CPU/disk.

**`VIRTUAL_ENV` warning** — An old `venv/` folder is activated in your shell. Run `deactivate` before `uv run`, or delete it with `rm -rf venv`.
