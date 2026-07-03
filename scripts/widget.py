"""Widget-API layer for TradingView Desktop.

All chart interaction resolves through ONE JS entrypoint (`__tvResolveChart`)
so a future TradingView rename is a one-line fix. Each function returns a JS
string that bridge.evaluate() runs; async chart methods are wrapped in Promises
and awaited via CDP awaitPromise.

See references/internal-api.md for the discovered method set.
"""
from __future__ import annotations

import json

# Human aliases → TradingView resolution codes.
INTERVAL_ALIASES = {
    "1m": "1", "3m": "3", "5m": "5", "15m": "15", "30m": "30",
    "45m": "45", "1h": "60", "2h": "120", "3h": "180", "4h": "240",
    "1d": "1D", "d": "1D", "1w": "1W", "w": "1W", "1mo": "1M", "m": "1M",
}


def normalize_interval(value: str) -> str:
    """Map a human alias (15m, 1h, 1D) to a TradingView code; pass through codes."""
    v = value.strip()
    return INTERVAL_ALIASES.get(v.lower(), v)

# The single resolver. Returns the active chart object, or throws a clear error.
RESOLVER = r"""
function __tvResolveChart(){
  var api = window.TradingViewApi;
  if (!api || typeof api.activeChart !== 'function')
    throw new Error('widget not found: window.TradingViewApi.activeChart missing');
  var ch = api.activeChart();
  if (!ch) throw new Error('widget not found: activeChart() returned null');
  return ch;
}
"""


def _wrap(body: str) -> str:
    """Embed the resolver + an IIFE body that returns a JSON-serialisable value."""
    return f"(function(){{ {RESOLVER}\n{body} }})()"


# -- reads ------------------------------------------------------------------

def get_info() -> str:
    """Return {symbol, resolution} of the active chart."""
    return _wrap(
        "var ch=__tvResolveChart();"
        "return JSON.stringify({symbol:ch.symbol(), resolution:ch.resolution()});"
    )


def get_visible_range() -> str:
    return _wrap("var ch=__tvResolveChart(); return JSON.stringify(ch.getVisibleRange());")


def get_visible_price_range() -> str:
    return _wrap("var ch=__tvResolveChart(); return JSON.stringify(ch.getVisiblePriceRange());")


def get_all_shapes() -> str:
    return _wrap("var ch=__tvResolveChart(); return JSON.stringify(ch.getAllShapes());")


def get_bar_geometry() -> str:
    """Return anchor info for resolving bar offsets to times.

    getVisibleBarsRange() gives the first/last REAL bar times (unlike
    getVisibleRange().to, which is the future-padded right edge). We anchor bar
    offsets to `lastBarTime` and derive seconds-per-bar from the resolution.
    """
    return _wrap(
        "var ch=__tvResolveChart();"
        "var b=ch.getVisibleBarsRange();"
        "return JSON.stringify({firstBarTime:b.from, lastBarTime:b.to,"
        " resolution:ch.resolution()});"
    )


# Resolution code -> seconds per bar (calendar approximation for D/W/M).
def resolution_seconds(res: str) -> int:
    r = res.strip().upper()
    unit = {"S": 1, "D": 86400, "W": 604800, "M": 2592000}
    if r and r[-1] in unit:
        return int(r[:-1] or 1) * unit[r[-1]]
    return int(r) * 60  # plain number = minutes


# -- symbol / timeframe (async → Promise) -----------------------------------

def set_symbol(symbol: str) -> str:
    sym = json.dumps(symbol)
    return _wrap(
        f"var ch=__tvResolveChart();"
        f"return new Promise(function(res){{ ch.setSymbol({sym}, function(){{"
        f"  res(JSON.stringify({{symbol:ch.symbol()}})); }}); }});"
    )


def set_resolution(res: str) -> str:
    r = json.dumps(res)
    return _wrap(
        f"var ch=__tvResolveChart();"
        f"return new Promise(function(resolve){{ ch.setResolution({r}, function(){{"
        f"  resolve(JSON.stringify({{resolution:ch.resolution()}})); }}); }});"
    )


# -- drawings ---------------------------------------------------------------

def create_shape(point: dict, shape: str, overrides: dict | None = None,
                 text: str | None = None) -> str:
    """One-point shape, e.g. horizontal_line at {time, price}."""
    opts = {"shape": shape}
    if overrides:
        opts["overrides"] = overrides
    if text is not None:
        opts["text"] = text
    return _wrap(
        f"var ch=__tvResolveChart();"
        f"return Promise.resolve(ch.createShape({json.dumps(point)}, {json.dumps(opts)}))"
        f".then(function(id){{ return JSON.stringify({{id:id}}); }});"
    )


def create_multipoint_shape(points: list[dict], shape: str,
                            overrides: dict | None = None,
                            text: str | None = None) -> str:
    """Multi-point shape: trend_line, rectangle, fib_retracement."""
    opts = {"shape": shape}
    if overrides:
        opts["overrides"] = overrides
    if text is not None:
        opts["text"] = text
    return _wrap(
        f"var ch=__tvResolveChart();"
        f"return Promise.resolve(ch.createMultipointShape({json.dumps(points)}, {json.dumps(opts)}))"
        f".then(function(id){{ return JSON.stringify({{id:id}}); }});"
    )


def remove_entity(shape_id: str) -> str:
    return _wrap(
        f"var ch=__tvResolveChart(); ch.removeEntity({json.dumps(shape_id)});"
        f"return JSON.stringify({{removed:{json.dumps(shape_id)}}});"
    )


def remove_all_shapes() -> str:
    return _wrap("var ch=__tvResolveChart(); ch.removeAllShapes(); return JSON.stringify({removed:'all'});")
