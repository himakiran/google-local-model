import json
import PyChromeDevTools

def cdp_value(raw):
    """Unwrap PyChromeDevTools (result, error) tuple and return the inner result object."""
    response = raw[0] if isinstance(raw, tuple) else raw
    return response.get('result', {}).get('result', {})

# 1. Connect and enable Runtime
chrome = PyChromeDevTools.ChromeInterface()
chrome.Runtime.enable()

# 2. Diagnostics: Chrome version + all known AI API names
diag_js = """
JSON.stringify({
    userAgent:         navigator.userAgent,
    hasAi:             typeof ai !== 'undefined',
    hasWindowAi:       typeof window.ai !== 'undefined',
    hasLanguageModel:  typeof ai !== 'undefined' && typeof ai.languageModel !== 'undefined',
    hasWindowLM:       typeof window.LanguageModel !== 'undefined',
})
"""
diag_raw = chrome.Runtime.evaluate(expression=diag_js)
diag_val = cdp_value(diag_raw).get('value')
print(f"Diagnostics: {diag_val}")

diag = json.loads(diag_val) if diag_val else {}
has_lm = diag.get('hasWindowLM') or diag.get('hasAi')
if not has_lm:
    print("\nError: No AI language model API found in this Chrome session.")
    exit(1)

# Use the correct API name based on Chrome version
# Chrome 131+: window.LanguageModel (W3C standard)
# Chrome <131:  ai.languageModel (old origin-trial API)
api_create = "LanguageModel.create" if diag.get('hasWindowLM') else "ai.languageModel.create"

# 4. Define the prompt
prompt_text = "Describe the working of chrome browser"

js_code = f"""
(async () => {{
    const session = await {api_create}();
    const result = await session.prompt("{prompt_text}");
    return result;
}})();
"""

print("Gemini Nano is thinking... (first run may take 1-3 min while model initializes)")

# 5. Store result in window global via JS, then poll for it.
#    awaitPromise=True + long inference causes PyChromeDevTools to time out,
#    so we fire-and-forget the async work and poll window._aiResult instead.
fire_js = f"""
window._aiResult = null;
window._aiError  = null;
(async () => {{
    try {{
        const session = await {api_create}();
        window._aiResult = await session.prompt("{prompt_text}");
    }} catch(e) {{
        window._aiError = e.toString();
    }}
}})();
"""
chrome.Runtime.evaluate(expression=fire_js)

# 6. Poll until the result is ready (up to 5 minutes)
import time
poll_js = "JSON.stringify({result: window._aiResult, error: window._aiError})"
for i in range(60):
    time.sleep(5)
    raw = chrome.Runtime.evaluate(expression=poll_js)
    response = raw[0] if isinstance(raw, tuple) else raw
    val = response.get('result', {}).get('result', {}).get('value') if response else None
    if val:
        state = json.loads(val)
        if state.get('result') is not None:
            print("\n--- AI RESPONSE ---")
            print(state['result'])
            break
        if state.get('error'):
            print(f"Error from model: {state['error']}")
            break
        print(f"  ...still thinking ({(i+1)*5}s elapsed)")
else:
    print("Error: Timed out after 5 minutes waiting for model response.")
