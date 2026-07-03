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
import keyboard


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


def _safe_info(b) -> dict:
    """Read symbol/tf, or {} if the widget API is unavailable (keyboard mode)."""
    try:
        return _read_info(b)
    except BridgeError:
        return {}


def _wait_until(b, key: str, want: str, timeout: float = 10.0) -> bool:
    """Poll active chart until info[key] == want (case-insensitive), or timeout.
    Returns False if the widget API can't be read (e.g. keyboard fallback)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        info = _safe_info(b)
        if not info:
            return False  # widget unreadable; caller relies on fallback's own waits
        if str(info.get(key, "")).lower() == want.lower():
            return True
        time.sleep(0.25)
    return False


def _widget_or_keyboard(b, widget_js, kb_fn, kb_arg) -> None:
    """Run a widget-API call; on 'widget not found' retry once via keyboard."""
    try:
        b.evaluate(widget_js)
    except BridgeError as e:
        if "widget not found" not in str(e):
            raise
        print(f"WARNING: widget API unavailable, using keyboard fallback ({e})",
              file=sys.stderr)
        kb_fn(b, kb_arg)


def cmd_symbol(args) -> int:
    try:
        with Bridge(args.port) as b:
            _widget_or_keyboard(b, widget.set_symbol(args.symbol),
                                keyboard.set_symbol_kb, args.symbol)
            ok = _wait_until(b, "symbol", args.symbol)
            cur = _safe_info(b).get("symbol", "(unreadable - fallback mode)")
            if not ok:
                print(f"WARNING: symbol is {cur!r}, expected {args.symbol!r} "
                      f"(may differ in exchange prefix, or fallback mode)",
                      file=sys.stderr)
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
            _widget_or_keyboard(b, widget.set_resolution(code),
                                keyboard.set_interval_kb, code)
            ok = _wait_until(b, "resolution", code)
            cur = _safe_info(b).get("resolution", "(unreadable - fallback mode)")
            if not ok:
                print(f"WARNING: timeframe is {cur!r}, expected {code!r} "
                      f"(or fallback mode)", file=sys.stderr)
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
            b.fit_scale()    # auto-fit: JS setAutoScale won't repaint on TF switch
            time.sleep(0.5)
            info = _read_info(b)
            print(f"symbol: {info['symbol']}  timeframe: {info['resolution']}")
            if args.screenshot:
                print(f"screenshot: {b.screenshot(args.screenshot)}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def _resolve_point(spec: str, geom: dict) -> dict:
    """Parse 'time,price' into {time,price}. time >= 1e8 = absolute unix seconds;
    otherwise it's a bar offset (negative = bars back from the last visible bar)."""
    try:
        t_str, p_str = spec.split(",")
        t_val, price = float(t_str), float(p_str)
    except ValueError:
        raise BridgeError(f"Bad point {spec!r}; expected 'time,price' e.g. '-50,24100'")
    if abs(t_val) >= 1e8:
        time_s = int(t_val)  # absolute unix seconds
    else:
        sec_per_bar = widget.resolution_seconds(geom["resolution"])
        # offset from the LAST REAL bar (negative = bars back)
        time_s = int(geom["lastBarTime"] + t_val * sec_per_bar)
    return {"time": time_s, "price": price}


def _overrides(args) -> dict:
    ov = {}
    if getattr(args, "color", None):
        ov["linecolor"] = args.color
    if getattr(args, "width", None):
        ov["linewidth"] = args.width
    return ov


def cmd_draw(args) -> int:
    try:
        with Bridge(args.port) as b:
            geom = json.loads(b.evaluate(widget.get_bar_geometry()))
            ov = _overrides(args)
            text = getattr(args, "text", None)
            if args.kind == "hline":
                # horizontal_line still needs a time anchor; use the right edge.
                pt = {"time": int(geom["lastBarTime"]), "price": args.price}
                js = widget.create_shape(pt, "horizontal_line", ov or None, text)
            elif args.kind == "text":
                pt = _resolve_point(args.at, geom)
                js = widget.create_shape(pt, "text", ov or None, text or "")
            else:
                p1 = _resolve_point(args.p1, geom)
                p2 = _resolve_point(args.p2, geom)
                shape = {"trend": "trend_line", "rect": "rectangle",
                         "fib": "fib_retracement"}[args.kind]
                js = widget.create_multipoint_shape([p1, p2], shape, ov or None, text)
            res = json.loads(b.evaluate(js))
            print(f"shape id: {res['id']}")
            if args.screenshot:
                print(f"screenshot: {b.screenshot(args.screenshot)}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_shapes(args) -> int:
    try:
        with Bridge(args.port) as b:
            shapes = json.loads(b.evaluate(widget.get_all_shapes()))
            if not shapes:
                print("(no shapes)")
            for s in shapes:
                print(f"  {s.get('id')}  {s.get('name')}")
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_rm(args) -> int:
    try:
        with Bridge(args.port) as b:
            if args.all:
                if not args.yes:
                    print("Refusing to remove ALL shapes without --yes", file=sys.stderr)
                    return 2
                b.evaluate(widget.remove_all_shapes())
                print("removed: all shapes")
            elif args.id:
                b.evaluate(widget.remove_entity(args.id))
                print(f"removed: {args.id}")
            else:
                print("Specify a shape id or --all", file=sys.stderr)
                return 2
    except BridgeError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


def cmd_selftest(args) -> int:
    """Exercise the full path: connect, read, switch TF and back, draw+delete,
    screenshot. Run after any TradingView update."""
    steps = []

    def ok(msg):
        steps.append(f"  PASS  {msg}")

    try:
        with Bridge(args.port) as b:
            title = b.evaluate("document.title")
            ok(f"connect ({title[:40]}...)")

            info0 = _read_info(b)
            ok(f"read symbol/tf: {info0['symbol']} @ {info0['resolution']}")
            orig_res = info0["resolution"]
            probe_res = "60" if orig_res == "15" else "15"

            b.evaluate(widget.set_resolution(probe_res))
            if not _wait_until(b, "resolution", probe_res):
                raise BridgeError(f"timeframe did not switch to {probe_res}")
            ok(f"switch timeframe -> {probe_res}")

            b.evaluate(widget.set_resolution(orig_res))
            _wait_until(b, "resolution", orig_res)
            ok(f"restore timeframe -> {orig_res}")

            geom = json.loads(b.evaluate(widget.get_bar_geometry()))
            pr = json.loads(b.evaluate(widget.get_visible_price_range()))
            test_price = round((pr["from"] + pr["to"]) / 2, 2)  # mid of visible prices
            pt = {"time": int(geom["lastBarTime"]), "price": test_price}
            res = json.loads(b.evaluate(
                widget.create_shape(pt, "horizontal_line",
                                    {"linecolor": "#888888"}, "selftest")))
            sid = res.get("id")
            if not sid:
                raise BridgeError("createShape returned no id")
            ok(f"draw test shape ({sid})")

            b.evaluate(widget.remove_entity(sid))
            shapes = json.loads(b.evaluate(widget.get_all_shapes()))
            if any(s.get("id") == sid for s in shapes):
                raise BridgeError("test shape was not removed")
            ok("remove test shape")

            path = b.screenshot(args.screenshot or "/tmp/tv_selftest.png")
            ok(f"screenshot -> {path}")

            b.fit_scale()
            ok("fit scale")
    except BridgeError as e:
        print("\n".join(steps))
        print(f"  FAIL  {e}", file=sys.stderr)
        return 1
    print("\n".join(steps))
    print("selftest: OK")
    return 0


def cmd_fit(args) -> int:
    try:
        with Bridge(args.port) as b:
            b.fit_scale()
            print("price scale reset to auto-fit")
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

    # draw <kind> ...
    dr = sub.add_parser("draw", help="Draw a shape on the chart")
    drsub = dr.add_subparsers(dest="kind", required=True)

    def _common(p):
        p.add_argument("--color")
        p.add_argument("--width", type=int)
        p.add_argument("--text")
        p.add_argument("--screenshot", metavar="PATH")
        p.set_defaults(func=cmd_draw)

    h = drsub.add_parser("hline", help="Horizontal line at a price")
    h.add_argument("--price", type=float, required=True)
    _common(h)

    for kind in ("trend", "rect", "fib"):
        k = drsub.add_parser(kind, help=f"{kind} between two points")
        k.add_argument("--p1", required=True, help="time,price (time>=1e8 abs, else bars back)")
        k.add_argument("--p2", required=True)
        _common(k)

    tx = drsub.add_parser("text", help="Text label at a point")
    tx.add_argument("--at", required=True, help="time,price")
    _common(tx)

    sh = sub.add_parser("shapes", help="List all shape ids + types")
    sh.set_defaults(func=cmd_shapes)

    rm = sub.add_parser("rm", help="Remove a shape by id, or --all")
    rm.add_argument("id", nargs="?")
    rm.add_argument("--all", action="store_true")
    rm.add_argument("--yes", action="store_true", help="confirm --all")
    rm.set_defaults(func=cmd_rm)

    st = sub.add_parser("selftest", help="End-to-end health check (run after TV updates)")
    st.add_argument("--screenshot", metavar="PATH")
    st.set_defaults(func=cmd_selftest)

    ft = sub.add_parser("fit", help="Reset price scale to auto-fit (axis double-click)")
    ft.add_argument("--screenshot", metavar="PATH")
    ft.set_defaults(func=cmd_fit)

    ss = sub.add_parser("screenshot", help="Capture the chart to a PNG")
    ss.add_argument("path")
    ss.set_defaults(func=cmd_screenshot)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
