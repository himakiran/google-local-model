import PyChromeDevTools


class CDPError(Exception):
    pass


class CDPConnection:
    """Thin wrapper over PyChromeDevTools. Owns the WebSocket; contains no JS."""

    def __init__(self, host: str = "localhost", port: int = 9222, timeout: int = 120):
        self._chrome = PyChromeDevTools.ChromeInterface(host=host, port=port, timeout=timeout)
        self._chrome.Runtime.enable()

    def evaluate(self, js: str) -> dict:
        """Execute JS synchronously and return the CDP result object."""
        raw = self._chrome.Runtime.evaluate(expression=js)
        response = raw[0] if isinstance(raw, tuple) else raw
        if response is None:
            raise CDPError("No response from Chrome (WebSocket timeout)")
        cdp = response.get("result", {})
        if cdp.get("exceptionDetails"):
            exc = cdp["exceptionDetails"]
            description = (
                exc.get("exception", {}).get("description")
                or exc.get("text")
                or "Unknown JS error"
            )
            raise CDPError(f"JS exception: {description}")
        return cdp.get("result", {})
