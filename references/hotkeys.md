# TradingView Desktop — Keyboard Fallback (verified)

Verified 2026-07-03 on TradingView Desktop (macOS) via CDP `Input.dispatchKeyEvent`.
Used only as a fallback when the widget API is unavailable ("widget not found").
Implemented in `keyboard.py`; wired as auto-retry in `tv symbol` / `tv interval`.

## Key dispatch requirements (learned empirically)

- **Bare CDP `char` events do NOT trigger TradingView hotkeys.** You must send
  real `keyDown` + `keyUp` with `windowsVirtualKeyCode` / `nativeVirtualKeyCode`
  (digits `0x30+n`, letters `ord(UPPER)`). Only then does typing open the
  interval box / symbol search.
- **Enter needs a full descriptor** to confirm dialogs: `key:"Enter"`,
  `code:"Enter"`, `windowsVirtualKeyCode:13`, `nativeVirtualKeyCode:13`, and
  `text:"\r"` on the keyDown. Without `code`/`text` the dialog stays open.
- **Focus first:** click the chart canvas (mid-left, ~35% w / 55% h, away from
  the floating drawing toolbar) so keystrokes reach the chart.

## Verified sequences

| Action | Sequence | Result |
|---|---|---|
| Change timeframe | focus → type code (e.g. `5`, `15`, `60`, `D`) → Enter | opens "Change interval" box, applies on Enter ✅ |
| Change symbol | focus → type ticker (e.g. `NSE:BANKNIFTY`) → Enter | opens symbol search, applies on Enter ✅ |

Confirmed: interval 5↔15 and symbol NIFTY↔BANKNIFTY both switch correctly.

## Deliberately NOT implemented

- Crosshair drawing via hotkeys (Alt+H etc.) and the price↔pixel calibration it
  needs. The widget API (`createShape` / `createMultipointShape`) draws reliably,
  so the keyboard path covers only symbol + timeframe. If a future TradingView
  update breaks the drawing API, `priceScale().coordinateToPrice(y)` (see
  internal-api.md) is the primitive to build calibration on.

## Verification after a TradingView update

The keyboard box/search UI can change. If `tv symbol`/`tv interval` fall back and
fail, re-check: does typing a digit on a focused chart still open "Change
interval"? Screenshot mid-sequence (type, then capture before Enter) to inspect.
