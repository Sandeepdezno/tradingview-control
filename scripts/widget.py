"""Widget-API layer for TradingView Desktop.

All chart interaction resolves through ONE JS entrypoint (`__tvResolveChart`)
so a future TradingView rename is a one-line fix. Each function returns a JS
string that bridge.evaluate() runs; async chart methods are wrapped in Promises
and awaited via CDP awaitPromise.

See references/internal-api.md for the discovered method set.
"""
from __future__ import annotations

import json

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


def get_all_shapes() -> str:
    return _wrap("var ch=__tvResolveChart(); return JSON.stringify(ch.getAllShapes());")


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
        f"var id=ch.createShape({json.dumps(point)}, {json.dumps(opts)});"
        f"return JSON.stringify({{id:id}});"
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
        f"var id=ch.createMultipointShape({json.dumps(points)}, {json.dumps(opts)});"
        f"return JSON.stringify({{id:id}});"
    )


def remove_entity(shape_id: str) -> str:
    return _wrap(
        f"var ch=__tvResolveChart(); ch.removeEntity({json.dumps(shape_id)});"
        f"return JSON.stringify({{removed:{json.dumps(shape_id)}}});"
    )


def remove_all_shapes() -> str:
    return _wrap("var ch=__tvResolveChart(); ch.removeAllShapes(); return JSON.stringify({removed:'all'});")
