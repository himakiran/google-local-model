# Implementation Plan: Multi-Modal Chatbot Web UI

## Context

The project currently has a single flat script (`prompt2.py`) that bridges Python to Chrome's on-device Gemini Nano via the Chrome DevTools Protocol (CDP). The goal is to graduate this into a full multi-modal chatbot web UI that accepts text, images, files, audio, and video — while building an extensible adapter layer so future Chrome API changes (the API already changed once: `ai.languageModel` → `window.LanguageModel`) only ever require touching one file. Each feature is delivered as a small, independently mergeable feature branch.

---

## Architecture

```
google-local-model/
├── app/
│   ├── __init__.py
│   ├── server.py              # FastAPI app, mounts static files, startup probe
│   ├── chrome_launcher.py     # Launches Chrome Canary with correct flags if not running
│   ├── cdp/
│   │   ├── __init__.py
│   │   ├── connection.py      # Thin CDPConnection wrapper over PyChromeDevTools
│   │   └── adapter.py         # SOLE owner of all JS that touches Chrome AI API
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── chat.py            # POST /api/chat, GET /api/chat/stream (SSE)
│   │   └── upload.py          # POST /api/upload, POST /api/transcribe
│   └── static/
│       ├── index.html
│       ├── style.css
│       └── chat.js
├── prompt2.py                 # Kept as legacy reference/fallback
└── pyproject.toml
```

### Adapter pattern (the key extensibility rule)
`app/cdp/adapter.py` is the **only** file that contains JavaScript strings referencing the Chrome AI API. All JS templates are named constants (`_JS_FIRE_TEXT`, `_JS_FIRE_STREAM`, `_JS_FIRE_IMAGE`, etc.). When Chrome renames or restructures the API:
- Update `probe()` detection logic
- Update the relevant `_JS_*` constant(s)
- No route, no frontend file, no test ever changes

`app/cdp/connection.py` holds the `ChromeInterface` instance and exposes a single `evaluate(js: str) -> str` method. It contains **no JS** — only the WebSocket mechanics.

---

## Feature Branches (in order)

### Branch 1: `feat/web-server-text-chat`
**Goal:** Working web UI for text-only chat, replaces CLI script. Automatically launches Chrome Canary with the correct flags if it is not already running.

**New dependencies:** `fastapi>=0.115`, `uvicorn[standard]>=0.30`

**Files to create:**
- `app/chrome_launcher.py` — `ensure_chrome_running()`:
  - Checks `http://localhost:9222/json` via `requests.get`; if reachable, does nothing
  - Otherwise calls `subprocess.Popen` with Chrome Canary binary path and flags:
    `--remote-debugging-port=9222 --remote-allow-origins=http://localhost:9222 --user-data-dir="/tmp/chrome_canary_dev"`
  - Polls `localhost:9222/json` up to 15 seconds until Chrome is ready
  - Raises `RuntimeError` with a clear message if Chrome Canary is not installed or fails to start
- `app/cdp/connection.py` — `CDPConnection(host, port)` wrapping `PyChromeDevTools.ChromeInterface`; `evaluate(js)` method; raises `CDPError` on failure
- `app/cdp/adapter.py` — `LanguageModelAdapter`; `probe()` detects `window.LanguageModel` vs `ai.languageModel`; `fire_prompt(text)` stores result in `window._aiResult`; `poll_result()` returns `{result, error}`
- `app/routes/chat.py` — `POST /api/chat` fires prompt; `GET /api/chat/stream` SSE polls every 2s and emits `data:` + `event: done`
- `app/server.py` — FastAPI app, mounts `app/static` at `/`; on startup calls `ensure_chrome_running()` then `adapter.probe()`
- `app/static/index.html` — chat bubbles layout, textarea, send button
- `app/static/style.css` — dark theme, bubble styling, typing indicator
- `app/static/chat.js` — `sendMessage()` POSTs then opens `EventSource`; appends bubbles on SSE events

**Port CDP logic from:** `prompt2.py` — reuse `cdp_value()` helper, fire-and-forget + poll pattern, `window._aiResult`/`_aiError` globals

**Verify:** `uv run -m uvicorn app.server:app --reload` → Chrome Canary launches automatically → open `http://localhost:8000` → send a message → see response

---

### Branch 2: `feat/streaming-tokens`
**Goal:** Stream tokens to the UI as they arrive.

**Files to modify:**
- `app/cdp/adapter.py` — add `fire_stream(text)` using `promptStreaming`; stores deltas in `window._aiChunks[]`, sets `window._aiDone`; add `poll_stream()` → `{chunks, done, error}`
  - JS must track `prev` string to emit only the new suffix each iteration (Chrome streams cumulative text, not deltas)
- `app/routes/chat.py` — SSE generator tracks `last_idx`; emits each new chunk as `data: {"text": "..."}` as it arrives
- `app/static/chat.js` — appends each chunk to the active message bubble in real time

**Verify:** Long prompt → words appear one by one in the chat bubble

---

### Branch 3: `feat/image-input`
**Goal:** Attach an image to a message; pass it to the model.

**New dependency:** `python-multipart` (for FastAPI file uploads)

**Files to create/modify:**
- `app/cdp/adapter.py` — add `_JS_FIRE_IMAGE` template: attempts multimodal input (`Blob` via `fetch(dataURL)`); on any exception falls back to text-only with a note
- `app/routes/upload.py` — `POST /api/upload`: validates MIME (images only), enforces 10MB limit, returns `{data_url: "data:image/...;base64,..."}`
- `app/routes/chat.py` — POST body gains optional `image_data_url: str | None`; routes to `fire_prompt_with_image()` when present
- `app/static/index.html` — file input (images), thumbnail preview in compose area
- `app/static/chat.js` — on file select: POST to `/api/upload`, store `data_url`, show preview; include in next send; clear after send

**Verify:** Attach a screenshot, ask "what's in this image?" → get description (or graceful fallback text if multimodal not supported)

---

### Branch 4: `feat/session-persistence`
**Goal:** Multi-turn conversation — model remembers prior messages.

**Files to modify:**
- `app/cdp/adapter.py` — new `_JS_CREATE_SESSION`: creates `window._aiSession` on first use, reuses it on subsequent calls; catches `QuotaExceededError` → sets `window._aiError = 'CONTEXT_EXCEEDED'`; add `reset_session()` sets `window._aiSession = null`
- `app/routes/chat.py` — handle `CONTEXT_EXCEEDED` by calling `reset_session()` and retrying once; add `POST /api/session/reset`
- `app/server.py` — maintain Python-side conversation history list `[{role, text}]` for UI display
- `app/static/index.html` — "New conversation" button
- `app/static/chat.js` — calls `/api/session/reset` and clears message history div on new conversation

**Verify:** Two related questions in sequence → second answer references first. "New conversation" → follow-up shows no memory of prior session.

---

### Branch 5: `feat/file-text-input`
**Goal:** Attach text files (`.txt`, `.md`, `.py`, `.json`) as model context.

**Files to modify:**
- `app/static/chat.js` — text files read via `FileReader.readAsText()` client-side (no upload); content sent inline in POST body as `file_context: {name, content}`
- `app/routes/chat.py` — if `file_context` present, prepend `"File: {name}\n---\n{content}\n---\n\nUser: {prompt}"` before sending to adapter; enforce 16,000 char limit
- `app/static/index.html` — file input accepts text MIME types; shows filename badge in compose area

**Verify:** Attach `prompt2.py`, ask "explain this script" → code-aware answer

---

### Branch 6: `feat/audio-input`
**Goal:** Record microphone audio; transcribe on-device; use as prompt text.

**No new Python packages needed** — transcription stays entirely in browser JS.

**Files to modify:**
- `app/static/index.html` — microphone toggle button
- `app/static/chat.js` — `webkitSpeechRecognition` for on-device transcription; on result, populate the text input; user can review/edit before sending

**Verify:** Click mic, speak a question → transcript appears in text field → submit as normal

---

### Branch 7: `feat/video-input`
**Goal:** Capture a webcam frame or extract a frame from a video file; feed it as an image.

**No new files beyond Branch 3's image path** — video is reused as image.

**Files to modify:**
- `app/static/index.html` — camera capture button; `<video>` preview element
- `app/static/chat.js` — `getUserMedia({video: true})` → render preview → on capture, draw frame to `<canvas>` → `canvas.toDataURL('image/jpeg', 0.8)` → reuse existing image upload flow from Branch 3. For video files: seek to 0, draw first frame.

**Verify:** Open camera, capture frame of something recognizable, ask "describe this scene"

---

### Branch 8: `feat/api-capability-probe`
**Goal:** Surface live Chrome API capabilities to the UI; show/hide input types based on what's actually available.

**Files to modify:**
- `app/cdp/adapter.py` — expand `probe()` to return full capability matrix: `{api_name, has_text, has_streaming, has_multimodal, chrome_version, model_status}`. Uses `LanguageModel.capabilities()` (Chrome spec) to get `available: 'readily' | 'downloadable' | 'no'`
- `app/routes/chat.py` — add `GET /api/capabilities` returning probe result
- `app/static/chat.js` — fetch capabilities on page load; show/hide image/audio/video buttons based on flags; show status badge ("Gemini Nano · ready" / "downloading…")

**Verify:** Disable a Chrome flag, restart server → corresponding UI button disappears and badge shows correct status

---

## End-to-End Verification (after all branches merged)

1. `uv run -m uvicorn app.server:app --reload` — Chrome Canary launches automatically
2. Open `http://localhost:8000`
3. Status badge shows "Gemini Nano · ready"
4. Send a text message → streaming response appears
5. Attach an image → model describes it
6. Attach a `.py` file → model explains the code
7. Click mic → speak → transcript populates input
8. Capture webcam frame → model describes scene
9. Ask a follow-up question → model remembers context
10. Click "New conversation" → follow-up shows no prior memory
