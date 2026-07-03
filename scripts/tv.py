#!/usr/bin/env python3
"""tv — CLI entrypoint for the TradingView control skill.

Phase 0/1 subcommands: status, connect, screenshot.
Later phases add: symbol, interval, view, draw, shapes, rm, selftest.
"""
from __future__ import annotations

import argparse
import sys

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

    ss = sub.add_parser("screenshot", help="Capture the chart to a PNG")
    ss.add_argument("path")
    ss.set_defaults(func=cmd_screenshot)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
