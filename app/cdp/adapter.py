import json
from .connection import CDPConnection, CDPError


class LanguageModelAdapter:
    """
    SOLE owner of all JavaScript that references Chrome's AI API.

    To absorb a future Chrome API rename or restructure:
      1. Update _JS_PROBE detection logic
      2. Update the relevant _JS_* constant(s)
      3. Nothing else in the codebase changes
    """

    # --- JS templates (parameterised with .format()) ---

    _JS_PROBE = """
    JSON.stringify({
        hasWindowLM: typeof window !== 'undefined' && typeof window.LanguageModel !== 'undefined',
        hasAiLM:     typeof ai !== 'undefined' && typeof ai.languageModel !== 'undefined',
        userAgent:   typeof navigator !== 'undefined' ? navigator.userAgent : 'unknown'
    })
    """

    _JS_FIRE_TEXT = """
    window._aiResult = null;
    window._aiError  = null;
    (async () => {{
        try {{
            const session = await {api}.create();
            window._aiResult = await session.prompt({prompt_json});
        }} catch(e) {{
            window._aiError = e.toString();
        }}
    }})();
    """

    _JS_POLL_RESULT = (
        "JSON.stringify({result: window._aiResult, error: window._aiError})"
    )

    # -------------------------------------------------------

    def __init__(self, connection: CDPConnection):
        self._conn = connection
        self._api: str | None = None

    def probe(self) -> dict:
        """Detect which API name Chrome exposes and store it for later calls."""
        result = self._conn.evaluate(self._JS_PROBE)
        data = json.loads(result.get("value", "{}"))
        if data.get("hasWindowLM"):
            self._api = "LanguageModel"
        elif data.get("hasAiLM"):
            self._api = "ai.languageModel"
        else:
            raise RuntimeError(
                "No Chrome AI API found.\n"
                "Enable #prompt-api-for-gemini-nano in chrome://flags and relaunch Chrome."
            )
        print(f"Chrome AI API detected: {self._api}  |  {data.get('userAgent', '')[:60]}")
        return data

    def fire_prompt(self, prompt_text: str) -> None:
        """Fire the prompt async into Chrome; result lands in window._aiResult."""
        js = self._JS_FIRE_TEXT.format(
            api=self._api,
            prompt_json=json.dumps(prompt_text),
        )
        self._conn.evaluate(js)

    def poll_result(self) -> dict:
        """Return {result: str|None, error: str|None} from window globals."""
        result = self._conn.evaluate(self._JS_POLL_RESULT)
        val = result.get("value")
        if val is None:
            return {"result": None, "error": None}
        return json.loads(val)
