# TradingView Control — a Claude Code skill

Drive **TradingView Desktop** from the command line (and from
[Claude Code](https://claude.com/claude-code)) over the Chrome DevTools Protocol.
Switch symbols and timeframes, read the live chart via screenshots, and draw
horizontal lines, trendlines, rectangles (supply/demand zones), Fibs and text —
all scriptable, all verifiable.

> **Analysis only.** This tool reads and annotates charts. It never places
> trades and has no access to order or position panels — by design.

Built as a Claude Code *skill*: drop it in `~/.claude/skills/` and Claude will
use it automatically when you say things like *"pull up BANKNIFTY on the hourly
and mark the supply zones."* It also works as a plain CLI without Claude.

---

## Demo

```
$ tv view NSE:BANKNIFTY 15m --screenshot /tmp/bn.png
symbol: NSE:BANKNIFTY  timeframe: 15
screenshot: /tmp/bn.png

$ tv draw rect --p1=-70,58160 --p2=18,58100 --color '#EF5350' --text "Supply zone"
shape id: c0E3WN

$ tv shapes
  c0E3WN  rectangle
```

Claude reads the screenshots it captures, so you can run a full
*screenshot → analyse → draw → verify* loop conversationally.

---

## How it works

TradingView Desktop is an Electron app. Launched with a remote-debugging port,
it exposes a Chrome DevTools Protocol (CDP) endpoint. The skill:

1. Connects to the chart page's CDP target over a WebSocket.
2. Calls TradingView's internal charting API (`window.TradingViewApi
   .activeChart()`) through `Runtime.evaluate` — for symbol/timeframe/drawings.
3. Captures the chart with `Page.captureScreenshot`.
4. Falls back to keyboard automation (`Input.dispatchKeyEvent`) for
   symbol/timeframe if the internal API is ever unavailable.

```
tv.py (CLI)  ──▶ bridge.py (CDP: connect / evaluate / screenshot / keys / fit)
                     ├─ widget.py    (resolves the chart object, wraps methods)
                     └─ keyboard.py  (keyboard fallback)
state: ~/.tv-skill-state.json   (caches the CDP target; auto-rediscovers if stale)
```

No official API keys, no paid data feed — it drives the app you already run.

---

## Requirements

- **macOS** with **TradingView Desktop** installed and logged in.
  (Ports/paths are macOS-specific; Windows/Linux need a tweaked launcher — PRs
  welcome.)
- **Python 3.9+**
- Python packages: `websockets`, `requests`

```bash
pip install -r requirements.txt
```

---

## Install

### As a Claude Code skill (recommended)

```bash
git clone https://github.com/<you>/tradingview-control.git \
  ~/.claude/skills/tradingview-control
pip install -r ~/.claude/skills/tradingview-control/requirements.txt
```

Claude Code auto-discovers skills in `~/.claude/skills/`. Start a new session and
it will trigger on TradingView-related requests. See
[`SKILL.md`](SKILL.md) for the trigger description Claude reads.

### As a standalone CLI

```bash
git clone https://github.com/<you>/tradingview-control.git
cd tradingview-control
pip install -r requirements.txt
# optional convenience alias:
alias tv='python3 '"$PWD"'/scripts/tv.py'
```

---

## Quick start

**1. Launch TradingView with the debug port** (fully quit it first if it's
already open without the flag):

```bash
scripts/launch_tv.sh          # launches + waits for the CDP endpoint, prints targets
```

**2. Check the connection:**

```bash
python3 scripts/tv.py status  # UP => ready
python3 scripts/tv.py info    # current symbol + timeframe
```

**3. Use it:**

```bash
python3 scripts/tv.py view NSE:NIFTY 15m --screenshot /tmp/chart.png
python3 scripts/tv.py draw hline --price 24350 --color '#EF5350' --text "supply"
```

---

## Commands

| Command | What it does |
|---|---|
| `tv status` | Is the CDP endpoint up? List page targets |
| `tv connect` | Print the chart page title (sanity check) |
| `tv info` | Current symbol + timeframe |
| `tv fit` | Reset the price scale to auto-fit |
| `tv symbol <SYMBOL>` | Set the chart symbol (e.g. `NSE:NIFTY`) |
| `tv interval <TF>` | Set timeframe — aliases `1m 5m 15m 30m 1h 4h 1D 1W` |
| `tv view <SYMBOL> <TF>` | Set both + auto-fit + verify |
| `tv draw hline --price P` | Horizontal line |
| `tv draw trend --p1=T,P --p2=T,P` | Trend line |
| `tv draw rect --p1=T,P --p2=T,P` | Rectangle (supply/demand zone) |
| `tv draw fib --p1=T,P --p2=T,P` | Fib retracement |
| `tv draw text --at=T,P --text "..."` | Text label |
| `tv shapes` | List shape ids + types |
| `tv rm <id>` / `tv rm --all --yes` | Remove one / all shapes |
| `tv selftest` | End-to-end health check |

Most commands accept `--screenshot PATH`. Drawing commands also take
`--color '#RRGGBB'`, `--width N`, and `--text "..."`.

### Point syntax for multi-point shapes

`time,price` where **time** is either:

- an **absolute unix-seconds** timestamp (≥ 1e8), or
- a **bar offset** (< 1e8): negative = bars back from the last bar
  (`-50,24100` = 50 bars back at 24100), positive = into the future (handy so a
  zone box extends to the right edge for the next session).

> Because argparse treats a leading `-` as a flag, pass negative anchors with
> `=`: `--p1=-50,24100` (not `--p1 -50,24100`).

---

## The analysis loop (with Claude)

1. `tv view <SYMBOL> <TF> --screenshot /tmp/x.png`
2. Claude reads the PNG — structure, levels, candles.
3. Draw levels/zones with `tv draw ...`.
4. `--screenshot` again; Claude verifies each shape sits where intended.

**Multi-timeframe workflow** — top-down Daily → 1H → 15m → 5m, screenshot each,
find confluence, then draw zones that extend right into the next session.

```bash
tv view NSE:BANKNIFTY 1D  --screenshot /tmp/d.png   # bias
tv view NSE:BANKNIFTY 1h  --screenshot /tmp/h.png   # structure
tv view NSE:BANKNIFTY 15m --screenshot /tmp/m.png   # zones
tv view NSE:BANKNIFTY 5m  --screenshot /tmp/e.png   # entries
```

---

## Troubleshooting

- **`tv status` says DOWN** — TradingView isn't running with the debug port.
  Fully quit it (⌘Q) and run `scripts/launch_tv.sh`.
- **"widget not found"** — same cause; the app is closed or was opened without
  the flag. `tv symbol`/`tv interval` auto-retry via keyboard and warn.
- **Higher timeframe looks like giant slivers** — the price scale didn't
  repaint after a switch. `tv view` auto-fits; otherwise run `tv fit`.
- **After a TradingView update something breaks** — run `tv selftest` to
  isolate the failing step. The internal API may have changed; re-run the
  discovery scan in [`references/internal-api.md`](references/internal-api.md)
  and update `widget.py`. All chart JS resolves through one function
  (`__tvResolveChart`), so fixes are localized.

---

## Project layout

```
tradingview-control/
├── SKILL.md                    # trigger + usage guide Claude reads
├── README.md                   # this file
├── requirements.txt
├── scripts/
│   ├── tv.py                   # CLI entrypoint
│   ├── bridge.py               # CDP: connect / evaluate / screenshot / keys / fit
│   ├── widget.py               # __tvResolveChart resolver + wrapped chart methods
│   ├── keyboard.py             # keyboard fallback (symbol + timeframe)
│   └── launch_tv.sh            # launch TradingView with the debug port
└── references/
    ├── internal-api.md         # discovered API paths, signatures, gotchas
    ├── hotkeys.md              # verified keyboard sequences
    └── design.md               # architecture + phase plan
```

---

## Safety & scope

- **Never trades.** No order/position interaction, ever.
- Drives **your own** running TradingView Desktop over a **localhost** debug
  port. Nothing is sent to third parties.
- Chart annotations are yours; TradingView autosaves your layout.

---

## Contributing

Issues and PRs welcome — especially a Windows/Linux launcher, more shape types,
and re-verification of the internal API against new TradingView builds. When the
API drifts, the discovery scan + single resolver make fixes small.

## License

MIT — see [`LICENSE`](LICENSE).

---

*Not affiliated with or endorsed by TradingView. "TradingView" is a trademark of
its respective owner. Use in accordance with TradingView's terms of service.*
