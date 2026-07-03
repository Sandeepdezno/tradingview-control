# TradingView Desktop — Internal Widget API

Discovered empirically on 2026-07-03, TradingView Desktop (macOS), chart page
`https://in.tradingview.com/chart/*`. If a TradingView update breaks the skill,
re-run the discovery scan (see bottom) and update these paths.

## Widget resolver

The widget object is the global **`window.TradingViewApi`** (an object). The
active chart is obtained via `TradingViewApi.activeChart()`. All chart methods
live on the active-chart object's prototype.

**Single source of truth:** `widget.py` injects one JS resolver,
`__tvResolveChart()`, which returns `activeChart()`. Every wrapped call goes
through it, so a future rename is a one-line fix here + in `widget.py`.

Fallback globals seen (not currently needed): `_exposed_chartWidgetCollection`,
`ChartApiInstance`, `widgetbar`.

## Verified method set on `activeChart()`

| Purpose | Method | Notes |
|---|---|---|
| Read symbol | `symbol()` | e.g. `"NSE:NIFTY"` |
| Read timeframe | `resolution()` | e.g. `"5"`, `"1D"` |
| Set symbol | `setSymbol(sym, cb?)` | async; use `onSymbolChanged` or poll |
| Set timeframe | `setResolution(res, cb?)` | async; codes `1/5/15/60/240/1D/1W` |
| Set chart type | `setChartType(n)` | candles/bars/line etc. |
| One-point shape | `createShape({time,price}, opts)` | e.g. `horizontal_line` |
| Multi-point shape | `createMultipointShape([p1,p2], opts)` | trend_line, rectangle, fib_retracement |
| Anchored shape | `createAnchoredShape(...)` | pixel/relative anchors |
| Get one shape | `getShapeById(id)` | |
| List shapes | `getAllShapes()` | `[{id, name}, ...]` |
| Remove one | `removeEntity(id)` | |
| Remove all | `removeAllShapes()` | |
| Visible time range | `getVisibleRange()` | `{from, to}` unix seconds |
| Visible bars range | `getVisibleBarsRange()` | bar indices |
| Visible price range | `getVisiblePriceRange()` | `{from, to}` |
| Series data export | `exportData(opts?)` | OHLC rows |
| Series object | `getSeries()` | |

## Event subscriptions (for wait-until-loaded)

`onSymbolChanged()`, `onIntervalChanged()`, `onDataLoaded()`, `dataReady(cb)`,
`whenChartReady(cb)`, `onVisibleRangeChanged()`. These return subscription
objects with `.subscribe(obj, fn)`. For CDP simplicity we prefer polling
`symbol()` / `resolution()` until they match, with a timeout.

## `TradingViewApi` top-level

Only `_activateChart` is enumerable as a function; `activeChart()` is present
and is the entrypoint we use.

## Drawing gotchas (verified 2026-07-03)

- `createShape` / `createMultipointShape` return a **Promise** that resolves to
  the shape id (not the id directly). widget.py wraps with
  `Promise.resolve(...).then(id => ...)` and relies on CDP `awaitPromise`.
- `horizontal_line` still requires a **`time`** anchor in the point, not just
  `price`. We anchor it to `getVisibleBarsRange().to` (last real bar).
- `getVisibleRange().to` is the **future-padded right edge** (empty area); using
  it as a bar-0 anchor puts shapes off-screen to the right. Use
  **`getVisibleBarsRange()`** which returns first/last REAL bar **times**.
- Bar-relative offsets: `time = lastBarTime + offset * resolution_seconds(res)`.
  Calendar approximation for D/W/M; good for modest offsets, verify via screenshot.
- Overrides that work: `linecolor`, `linewidth` (hex color, integer width).

## Price-scale auto-fit (IMPORTANT for higher-TF screenshots)

After a timeframe switch, the price axis keeps the previous viewport, so on a
higher TF the candles overflow and render as giant slivers. Diagnosis:
`priceScale().getVisiblePriceRange()` (data range) disagrees with the rendered
axis, and:

- `priceScale().setAutoScale(true)` / `setLocked(false)` / `setMode(0)` all
  **report success but do NOT repaint**. `isAutoScale()` returns true while the
  render stays wrong.
- `priceScale().setVisiblePriceRange({from,to})` stores the value (read-back
  confirms) but also **does not repaint**.
- What works: a **double-click on the price axis** (CDP
  `Input.dispatchMouseEvent`, `clickCount:2`, at `innerWidth-45, innerHeight/2`).
  Implemented as `Bridge.fit_scale()` / `tv fit`; `tv view` auto-fits after a
  switch.

Useful adjacent method: `priceScale().coordinateToPrice(y)` — maps a pixel to a
price (basis for keyboard-mode price↔pixel calibration in Phase 5).

## Re-discovery scan (paste into `tv eval` or bridge.evaluate)

```js
(function(){
  var out={};
  out.matchingKeys=Object.keys(window).filter(k=>/chart|tv|widget/i.test(k));
  var api=window.TradingViewApi;
  out.hasApi=typeof api;
  try{var ch=api.activeChart();out.symbol=ch.symbol();out.res=ch.resolution();
    out.methods=Object.getOwnPropertyNames(Object.getPrototypeOf(ch));}catch(e){out.err=e.message;}
  return JSON.stringify(out);
})()
```
