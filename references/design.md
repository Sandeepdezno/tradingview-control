# TradingView Desktop Control — Skill Design

**Date:** 2026-07-03
**Platform:** macOS (Darwin 25.x), `/Applications/TradingView.app`
**Transport:** Chrome DevTools Protocol (CDP) over `--remote-debugging-port=9222`
**Deps:** `websockets` (sync client), `requests`. No Playwright.

## Architecture

TradingView Desktop is an Electron app. We launch it with a CDP debug port,
discover the chart page target, hold a WebSocket to it, and drive the chart by
calling its internal JS widget API through `Runtime.evaluate`. Visual
verification is done via `Page.captureScreenshot`. A keyboard-injection fallback
(`Input.dispatchKeyEvent` / `dispatchMouseEvent`) exists for anything the JS API
can't reach.

```
tv.py (CLI)  ─▶ bridge.py (CDP: connect/evaluate/screenshot/keys)
                    │
                    ├─ widget.py   (resolves widget object, wraps chart methods)
                    └─ keyboard.py (hotkey fallback + price↔pixel calibration)
state: ~/.tv-skill-state.json (cached target id + ws url; auto re-discover if stale)
docs:  references/internal-api.md, hotkeys.md, troubleshooting.md
```

## Phases

- **P0 Launcher** — `launch_tv.sh`: port pre-check, `open -na TradingView --args
  --remote-debugging-port=9222`, poll `/json` for a `page` target, print targets.
- **P1 Bridge** — `bridge.py`: `list_targets`, `find_chart_target`, `connect`,
  `evaluate(js, await_promise)`, `screenshot(path)`, `press_keys`. State file
  caching + stale re-discovery. Checkpoint: `tv connect` prints title;
  `tv screenshot /tmp/chart.png` yields a readable PNG.
- **P2 Widget discovery** — empirically locate the widget global inside the live
  app (scan `window` keys, test getters like `activeChart().symbol()`). Verify
  the full method set (setSymbol/setResolution/createShape/createMultipointShape/
  getAllShapes/removeEntity/getVisibleRange/exportData). Document every working
  path in `references/internal-api.md`. All JS routes through one resolver so a
  future rename is a one-line fix. Fallback: read the `tradingview-mcp` repo;
  else promote keyboard mode (P5) to primary and flag the tradeoff.
- **P3 Symbol/timeframe** — `tv symbol`, `tv interval` (human aliases →
  1/5/15/60/240/1D/1W), `tv view <sym> <int> --screenshot`, all with
  wait-until-loaded verification (poll `symbol()`/data-ready, 10s timeout).
- **P4 Drawings** — hline/trend/rect/fib/text via createShape/
  createMultipointShape with `{time,price}`; bar-relative anchors (`-50,24100`)
  resolved via visible range/series. `tv shapes`, `tv rm <id>`, `tv rm --all`
  (guarded). Each draw returns shape id + optional `--screenshot`.
- **P5 Keyboard fallback** — `keyboard.py`: focus chart, dispatch key sequences;
  crosshair drawing needs price→pixel calibration (read two axis labels + y-px,
  linear/log fit). Auto-fallback on "widget not found", warn. Record verified
  hotkeys in `references/hotkeys.md`.
- **P6 SKILL.md + packaging** — pushy trigger, analysis loop, all commands,
  multi-timeframe workflow, hard rule (never trade / never touch order panels),
  `tv selftest`.
- **P7 End-to-end tests** — live scenarios + kill/relaunch reconnect.

## Definition of Done

- `tv selftest` passes after a fresh launch.
- All P7 scenarios succeed with drawings visually confirmed via screenshots.
- Internal API paths documented so post-update breakage is diagnosable fast.
- SKILL.md triggers on phrases like "look at BANKNIFTY on the hourly".

## Hard rules

Never place trades, never interact with order/position panels. Read + draw only.
