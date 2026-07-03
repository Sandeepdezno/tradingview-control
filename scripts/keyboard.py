"""Keyboard-fallback mode for TradingView Desktop.

Thin fallback used only when the widget API is unavailable ("widget not found").
Drives symbol + timeframe through TradingView's type-to-search / type-interval
shortcuts via CDP Input events. Deliberately does NOT do crosshair drawing or
price<->pixel calibration — the widget API handles drawings reliably.

Verified shortcuts live in references/hotkeys.md.
"""
from __future__ import annotations

import time


def _focus_chart(bridge) -> None:
    """Click the chart canvas so keystrokes are delivered to the chart, not a
    toolbar/input. Uses the middle-left area to avoid the floating drawing bar."""
    dims = _viewport(bridge)
    x, y = int(dims["w"] * 0.35), int(dims["h"] * 0.55)
    for typ in ("mousePressed", "mouseReleased"):
        bridge._send("Input.dispatchMouseEvent",
                     {"type": typ, "x": x, "y": y, "button": "left", "clickCount": 1})
    time.sleep(0.2)


def _viewport(bridge) -> dict:
    import json
    return json.loads(bridge.evaluate(
        "JSON.stringify({w:window.innerWidth, h:window.innerHeight})"))


def _vk(ch: str) -> int:
    """Windows virtual-key code for an alphanumeric char (0 if unknown)."""
    if ch.isdigit():
        return 0x30 + int(ch)          # '0'..'9' -> 0x30..0x39
    up = ch.upper()
    if "A" <= up <= "Z":
        return ord(up)                 # 'A'..'Z' -> 0x41..0x5A
    return 0


def _type(bridge, text: str) -> None:
    """Send real keyDown/keyUp per char so TradingView's hotkey handlers fire.
    A bare CDP 'char' event inserts text but does not trigger keydown shortcuts
    (e.g. the type-interval box), so we send keyDown(text)+keyUp with key codes."""
    for ch in text:
        vk = _vk(ch)
        down = {"type": "keyDown", "text": ch, "key": ch, "unmodifiedText": ch}
        if vk:
            down["windowsVirtualKeyCode"] = vk
            down["nativeVirtualKeyCode"] = vk
        bridge._send("Input.dispatchKeyEvent", down)
        up = {"type": "keyUp", "key": ch}
        if vk:
            up["windowsVirtualKeyCode"] = vk
            up["nativeVirtualKeyCode"] = vk
        bridge._send("Input.dispatchKeyEvent", up)
        time.sleep(0.05)


def _enter(bridge) -> None:
    for typ in ("keyDown", "keyUp"):
        ev = {"type": typ, "key": "Enter", "code": "Enter",
              "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13}
        if typ == "keyDown":
            ev["text"] = "\r"
        bridge._send("Input.dispatchKeyEvent", ev)
    time.sleep(0.4)


def _escape(bridge) -> None:
    for typ in ("keyDown", "keyUp"):
        bridge._send("Input.dispatchKeyEvent",
                     {"type": typ, "key": "Escape", "windowsVirtualKeyCode": 27})


def set_symbol_kb(bridge, symbol: str) -> None:
    """Type-to-search: focus chart, type the ticker, Enter to confirm."""
    _focus_chart(bridge)
    _type(bridge, symbol)
    time.sleep(0.5)   # let the symbol-search popup populate
    _enter(bridge)
    time.sleep(0.8)


def set_interval_kb(bridge, code: str) -> None:
    """Type-interval shortcut: focus chart, type the code (e.g. 15, 60, D), Enter.

    TradingView opens a small interval box when you type a number/letter on the
    focused chart; Enter applies it."""
    _focus_chart(bridge)
    _type(bridge, code)
    time.sleep(0.4)
    _enter(bridge)
    time.sleep(0.6)
