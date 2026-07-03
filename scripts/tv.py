#!/usr/bin/env python3
"""tv — CLI entrypoint for the TradingView control skill.

Phase 0/1 subcommands: status, connect, screenshot.
Later phases add: symbol, interval, view, draw, shapes, rm, selftest.
"""
from __future__ import annotations

import argparse
import sys
import time

import json

from bridge import Bridge, BridgeError, DEFAULT_PORT, list_targets
import widget


def cmd_status(args) -> int:
    try:
        targets = list_targets(args.port)
    except BridgeError as e:
        print(f"DOWN: {e}", file=sys.stderr)
        return 1
    pages = [t for t in targets if t.get("type") == "page"]
    print(f"UP: {len(targets)} targets, {len(pages)} page(s) on port {args.port}")
    for t in pages:
        print(f"  - {t.get('title')!r}  {t.get('url')}")
    return 0


def cmd_connect(args) -> int:
    try:
        with Bridge(args.port) as b:
            title = b.evaluate("document.title")
            print(f"Connected to chart page: {title!r}")
            print(f"  target id: {b.target['id']}")
            print(f"  url: {b.target.get('url')}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_info(args) -> int:
    try:
        with Bridge(args.port) as b:
            info = json.loads(b.evaluate(widget.get_info()))
            print(f"symbol: {info['symbol']}")
            print(f"timeframe: {info['resolution']}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def _read_info(b) -> dict:
    return json.loads(b.evaluate(widget.get_info()))


def _wait_until(b, key: str, want: str, timeout: float = 10.0) -> bool:
    """Poll active chart until info[key] == want (case-insensitive), or timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if str(_read_info(b).get(key, "")).lower() == want.lower():
            return True
        time.sleep(0.25)
    return False


def cmd_symbol(args) -> int:
    try:
        with Bridge(args.port) as b:
            b.evaluate(widget.set_symbol(args.symbol))
            ok = _wait_until(b, "symbol", args.symbol)
            cur = _read_info(b)["symbol"]
            if not ok:
                print(f"WARNING: symbol is {cur!r}, expected {args.symbol!r} "
                      f"(may differ in exchange prefix)", file=sys.stderr)
            print(f"symbol: {cur}")
            if args.screenshot:
                print(f"screenshot: {b.screenshot(args.screenshot)}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_interval(args) -> int:
    code = widget.normalize_interval(args.interval)
    try:
        with Bridge(args.port) as b:
            b.evaluate(widget.set_resolution(code))
            ok = _wait_until(b, "resolution", code)
            cur = _read_info(b)["resolution"]
            if not ok:
                print(f"WARNING: timeframe is {cur!r}, expected {code!r}", file=sys.stderr)
            print(f"timeframe: {cur}  (from {args.interval!r})")
            if args.screenshot:
                print(f"screenshot: {b.screenshot(args.screenshot)}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_view(args) -> int:
    code = widget.normalize_interval(args.interval)
    try:
        with Bridge(args.port) as b:
            b.evaluate(widget.set_symbol(args.symbol))
            _wait_until(b, "symbol", args.symbol)
            b.evaluate(widget.set_resolution(code))
            _wait_until(b, "resolution", code)
            time.sleep(1.0)  # let bars paint after both changes
            info = _read_info(b)
            print(f"symbol: {info['symbol']}  timeframe: {info['resolution']}")
            if args.screenshot:
                print(f"screenshot: {b.screenshot(args.screenshot)}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_screenshot(args) -> int:
    try:
        with Bridge(args.port) as b:
            path = b.screenshot(args.path)
            print(f"Saved screenshot: {path}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    p = argparse.ArgumentParser(prog="tv", description="Control TradingView Desktop.")
    p.add_argument("--port", type=int, default=DEFAULT_PORT)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show CDP endpoint + page targets").set_defaults(func=cmd_status)
    sub.add_parser("connect", help="Connect and print the chart page title").set_defaults(func=cmd_connect)
    sub.add_parser("info", help="Print active chart symbol + timeframe").set_defaults(func=cmd_info)

    sy = sub.add_parser("symbol", help="Set the chart symbol, e.g. NSE:NIFTY")
    sy.add_argument("symbol")
    sy.add_argument("--screenshot", metavar="PATH")
    sy.set_defaults(func=cmd_symbol)

    iv = sub.add_parser("interval", help="Set timeframe (1m 5m 15m 1h 4h 1D 1W)")
    iv.add_argument("interval")
    iv.add_argument("--screenshot", metavar="PATH")
    iv.set_defaults(func=cmd_interval)

    vw = sub.add_parser("view", help="Set symbol + interval, then optionally screenshot")
    vw.add_argument("symbol")
    vw.add_argument("interval")
    vw.add_argument("--screenshot", metavar="PATH")
    vw.set_defaults(func=cmd_view)

    ss = sub.add_parser("screenshot", help="Capture the chart to a PNG")
    ss.add_argument("path")
    ss.set_defaults(func=cmd_screenshot)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
