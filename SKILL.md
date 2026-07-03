---
name: tradingview-control
description: >-
  Control and analyze the user's TradingView Desktop charts on macOS. Use
  WHENEVER the user mentions TradingView, chart analysis, "look at" / "pull up" /
  "analyse" any symbol's chart, marking support/resistance, drawing
  trendlines / fibs / supply-demand zones / horizontal levels, switching symbols
  or timeframes, or multi-timeframe analysis (e.g. "look at BANKNIFTY on the
  hourly", "mark the supply zones on XAUUSD", "draw the trendline on NIFTY 15m").
  Reads the live chart via screenshots and the internal widget API; draws
  shapes; never places trades.
---

# TradingView Desktop Control

Drives the user's **TradingView Desktop** app on macOS over the Chrome DevTools
Protocol (CDP). You read the live chart (screenshots + exact data), switch
symbol/timeframe, and draw shapes. All commands go through one CLI:
`python3 scripts/tv.py <subcommand>` (run from this skill's `scripts/` dir).

## HARD RULE — analysis only

**Never place trades. Never click Buy/Sell, order tickets, or position panels.**
You read and annotate charts only. If the user asks to place an order, decline
and tell them to do it themselves.

## Prerequisite: launch with the debug port

TradingView must be running with `--remote-debugging-port=9222`. Check first:

```bash
python3 scripts/tv.py status      # UP => ready; DOWN => launch it
scripts/launch_tv.sh              # launches + waits for the CDP endpoint
```

If `status` is DOWN or a command errors with "widget not found", the app is
either closed or was opened without the debug flag — tell the user to fully quit
TradingView (Cmd+Q) and re-run `launch_tv.sh`.

## The analysis loop

1. **Set the view:** `tv view <SYMBOL> <interval> --screenshot /tmp/x.png`
   (auto-fits the price scale so the chart is readable).
2. **Read the image** — Read the PNG to see structure, levels, candles.
3. **(Optional) exact numbers:** the on-chart OHLC legend is in the screenshot;
   for precise levels read them off the price axis in the image.
4. **Draw** levels/zones with `tv draw ...` (each takes `--screenshot` to verify).
5. **Verify** — Read the returned screenshot and confirm each shape sits where
   intended. Adjust if not.

## Commands

```bash
tv status                         # is the CDP endpoint up? list page targets
tv connect                        # print the chart page title (sanity check)
tv info                           # current symbol + timeframe
tv fit [--screenshot P]           # reset price scale to auto-fit (see note)

tv symbol NSE:NIFTY [--screenshot P]
tv interval 15m                   # aliases: 1m 5m 15m 30m 1h 4h 1D 1W -> TV codes
tv view NSE:NIFTY 15m [--screenshot P]   # set both, auto-fit, verify

# drawings (each returns a shape id; add --screenshot P to verify)
tv draw hline --price 24350 [--color '#EF5350' --width 2 --text "supply"]
tv draw trend --p1=<time,price> --p2=<time,price>     # trend_line
tv draw rect  --p1=<time,price> --p2=<time,price>     # supply/demand zone
tv draw fib   --p1=<time,price> --p2=<time,price>     # fib_retracement
tv draw text  --at=<time,price> --text "note"

tv shapes                         # list shape ids + types
tv rm <id>                        # remove one shape
tv rm --all --yes                 # remove ALL (guarded by --yes)

tv selftest                       # end-to-end health check (run after TV updates)
```

### Point syntax for multi-point shapes

`time,price` where **time** is either:
- an absolute **unix-seconds** timestamp (>= 1e8), or
- a **bar offset** (< 1e8): negative = bars back from the last real bar, e.g.
  `-50,24100` = 50 bars back at price 24100. Positive extends into the future
  (useful so a zone box reaches the right edge for tomorrow's session).

Because argparse reads a leading `-` as a flag, pass negative anchors with `=`:
`--p1=-50,24100` (NOT `--p1 -50,24100`).

## Multi-timeframe workflow (recommended for "analyse X")

Top-down: **Daily bias → 1H structure → 15m entries**, screenshotting each.

```bash
tv view NSE:NIFTY 1D  --screenshot /tmp/d.png    # bias + major zones
tv view NSE:NIFTY 1h  --screenshot /tmp/h.png    # structure, swing points
tv view NSE:NIFTY 15m --screenshot /tmp/m.png    # precise entry zones
```

Read each PNG, identify confluence, then draw zones (rectangles) that extend to
the right edge (positive time offset) so they frame the next session. Verify
with a final screenshot.

## Price-scale note (important)

Switching to a higher timeframe leaves the axis zoomed to the old range, so
candles overflow and look like giant slivers. `tv view` auto-fits, but if a
chart still looks wrong run `tv fit`. (Root cause + details in
`references/internal-api.md` — the JS auto-scale call doesn't repaint; only an
axis double-click does.)

## Keyboard fallback (automatic)

If the widget API is ever unavailable ("widget not found"), `tv symbol` and
`tv interval` automatically retry once via keyboard (type-to-search / type-
interval), printing a WARNING. In fallback mode the widget-based verification
can't read back, so confirm with a screenshot instead. Drawings have no keyboard
fallback — they rely on the widget API. Details: `references/hotkeys.md`.

## When something breaks

- `tv selftest` isolates which step fails (connect / read / switch / draw /
  screenshot).
- "widget not found" => app closed or launched without the debug port.
- After a TradingView update, method names may change — re-run the discovery
  scan at the bottom of `references/internal-api.md` and update `widget.py`.
  All chart JS resolves through one function (`__tvResolveChart`), so fixes are
  localized.

## Files

- `scripts/tv.py` — CLI entrypoint.
- `scripts/bridge.py` — CDP: connect, evaluate, screenshot, mouse/keys, fit.
- `scripts/widget.py` — the `__tvResolveChart` resolver + wrapped chart methods.
- `references/internal-api.md` — discovered API paths, signatures, gotchas.
- `references/design.md` — architecture + phase plan.
