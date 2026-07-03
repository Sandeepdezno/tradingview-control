"""CDP bridge to TradingView Desktop.

Phase 1: target discovery, persistent websocket, evaluate(), screenshot(),
press_keys(). Caches the chosen target in ~/.tv-skill-state.json and
auto-rediscovers when the cache is stale.
"""
from __future__ import annotations

import base64
import itertools
import json
import os
from pathlib import Path
from typing import Any, Optional

import requests
from websockets.sync.client import connect as ws_connect

DEFAULT_PORT = 9222
STATE_FILE = Path.home() / ".tv-skill-state.json"


class BridgeError(RuntimeError):
    pass


def _base(port: int) -> str:
    return f"http://localhost:{port}"


def list_targets(port: int = DEFAULT_PORT) -> list[dict]:
    """GET /json — all CDP targets."""
    try:
        r = requests.get(f"{_base(port)}/json", timeout=5)
        r.raise_for_status()
        return r.json()
    except requests.RequestException as e:
        raise BridgeError(
            f"Cannot reach CDP endpoint on port {port}. "
            f"Is TradingView running with --remote-debugging-port={port}? "
            f"Run launch_tv.sh first. ({e})"
        )


def find_chart_target(port: int = DEFAULT_PORT) -> dict:
    """Pick the chart page — a 'page' target, not devtools/service worker."""
    targets = list_targets(port)
    pages = [t for t in targets if t.get("type") == "page"]
    if not pages:
        raise BridgeError("No 'page' targets found. Is the chart window open?")

    def score(t: dict) -> int:
        s = 0
        url = (t.get("url") or "").lower()
        title = (t.get("title") or "").lower()
        if "devtools://" in url:
            return -100
        if "tradingview" in url or "tradingview" in title:
            s += 10
        if "chart" in url or "chart" in title:
            s += 5
        if url.startswith("http"):
            s += 2
        return s

    pages.sort(key=score, reverse=True)
    return pages[0]


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_state(state: dict) -> None:
    try:
        STATE_FILE.write_text(json.dumps(state, indent=2))
    except OSError:
        pass


class Bridge:
    """A persistent CDP connection to one target."""

    def __init__(self, port: int = DEFAULT_PORT):
        self.port = port
        self.target: Optional[dict] = None
        self._ws = None
        self._ids = itertools.count(1)

    # -- connection ---------------------------------------------------------
    def connect(self, rediscover: bool = False) -> dict:
        """Connect to the cached target, or (re)discover the chart target."""
        state = _load_state()
        cached_id = state.get("target_id") if state.get("port") == self.port else None

        target = None
        if cached_id and not rediscover:
            for t in list_targets(self.port):
                if t.get("id") == cached_id and t.get("type") == "page":
                    target = t
                    break  # cache still valid

        if target is None:
            target = find_chart_target(self.port)  # stale/first run → rediscover
            _save_state({"port": self.port, "target_id": target["id"]})

        self.target = target
        self._ws = ws_connect(target["webSocketDebuggerUrl"], max_size=None)
        return target

    def close(self) -> None:
        if self._ws is not None:
            try:
                self._ws.close()
            finally:
                self._ws = None

    def __enter__(self) -> "Bridge":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # -- low-level CDP ------------------------------------------------------
    def _send(self, method: str, params: Optional[dict] = None) -> dict:
        if self._ws is None:
            raise BridgeError("Not connected. Call connect() first.")
        msg_id = next(self._ids)
        self._ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
        # Read until we get the matching response id (skip events).
        while True:
            raw = self._ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == msg_id:
                if "error" in msg:
                    raise BridgeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})

    # -- high-level ---------------------------------------------------------
    def evaluate(self, js: str, await_promise: bool = True) -> Any:
        """Runtime.evaluate with returnByValue; surfaces JS exceptions."""
        result = self._send(
            "Runtime.evaluate",
            {
                "expression": js,
                "returnByValue": True,
                "awaitPromise": await_promise,
                "userGesture": True,
            },
        )
        if result.get("exceptionDetails"):
            ex = result["exceptionDetails"]
            desc = ex.get("exception", {}).get("description") or ex.get("text")
            raise BridgeError(f"JS exception: {desc}")
        return result.get("result", {}).get("value")

    def screenshot(self, path: str) -> str:
        """Page.captureScreenshot → PNG at path. Returns the path."""
        result = self._send("Page.captureScreenshot", {"format": "png"})
        data = result.get("data")
        if not data:
            raise BridgeError("Empty screenshot data.")
        out = Path(path).expanduser()
        out.write_bytes(base64.b64decode(data))
        return str(out)

    def fit_scale(self) -> None:
        """Double-click the price axis to reset the scale to auto-fit.

        The JS priceScale().setAutoScale(true) reports success but does not
        repaint after a timeframe switch; the axis double-click does. Coords are
        derived from the live viewport so this survives window resizes.
        """
        size = self.evaluate(
            "JSON.stringify({w:window.innerWidth, h:window.innerHeight})"
        )
        dims = json.loads(size)
        x = dims["w"] - 45   # right price-axis gutter
        y = dims["h"] // 2
        for _ in range(2):
            for typ in ("mousePressed", "mouseReleased"):
                self._send("Input.dispatchMouseEvent",
                           {"type": typ, "x": x, "y": y,
                            "button": "left", "clickCount": 2})

    def press_keys(self, text: str, enter: bool = False) -> None:
        """Type text via Input.dispatchKeyEvent (fallback mode helper)."""
        for ch in text:
            for typ in ("keyDown", "keyUp"):
                self._send(
                    "Input.dispatchKeyEvent",
                    {"type": "char" if typ == "keyDown" else "keyUp", "text": ch},
                )
        if enter:
            self._send("Input.dispatchKeyEvent",
                       {"type": "keyDown", "key": "Enter", "windowsVirtualKeyCode": 13})
            self._send("Input.dispatchKeyEvent",
                       {"type": "keyUp", "key": "Enter", "windowsVirtualKeyCode": 13})
