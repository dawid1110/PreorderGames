# Preorder Hub 3.3 — Adaptive GUI Preview 1

**Branch candidate:** `dev/3.3-adaptive-gui-p1` (base: packaged 3.3 DEV 1). Release tag for frontend cache: `20261210-gui1`. Not DEV 2/3/4 integration; data integrity and session changes remain outstanding. Not a production release.

## Changes
- Graphite/Ocean palette, teal accent, neutral surfaces, semantic colors retained. App, public landing, policy/recovery pages, manifests and launch screenshots use the updated theme. Existing brand icon artwork retained.
- Dashboard has three summary cards at top, new responsive grid composition, bounded collection thumbnails, full-width workspace. Actual layout depends on CSS viewport width, not physical hardware.
- Mobile <768 CSS px: bottom navigation, full-width editor, touch-friendly controls, no horizontal scrolling in tested views. Tablet 768–1023: compact labelled rail. Desktop >=1024: full sidebar; larger screens use multi-column dashboard at 1251, 1600 and 2200 px. Short landscape view also supported.
- Existing app state/API contract, session logic, DB, migration and backend unchanged. Demo still isolated; release query strings updated consistently; original online-first worker behavior preserved.
- New test_adaptive_gui.py added to CI. Separate compact/wide logs are from final version. `matrix.log` from earlier run is not final and is excluded.
- Theme is currently dark only. Light/system theme, tile dragging, layout presets and density preferences remain Preview 2. Physical device, real network, installation/service worker, zoom/DPI, accessibility and performance verification remain open.

## Safe local use
From extracted root, `python -m http.server 8765 --bind 127.0.0.1`, then open `http://127.0.0.1:8765/v3/?demo=1`. Do not log into the test build using a production account: the normal config retains the production API address for compatibility. The separately supplied standalone HTML is forced demo with network blocked, no backend or PWA installation. Changes in demo are in memory only. Use separate browser profile/origin from production.

## Regression
- Python: 41/41 (27 existing API, 11 foundation, 3 deployment).
- JS: 24 groups PWA, 45 route cases, 2 recovery cases; syntax checked.
- Chromium inline mocked API: existing login/register, account tools, feedback, export, admin, deletion and disabled signup tests passed. No real API calls.
- Adaptive matrix: 17 viewports from 320x640 to 5120x1440, including 915x412 landscape. 136 layout checks (6 views, preorders grid, resize for each). 17 interaction flows (details/editor/add offer/save) and demo isolation checks. Tested with inline assets and no real service worker. Evidence in `evidence/adaptive-gui/`.

## Acceptance
GO for local demo and further development. HOLD production deploy until DEV 2/3 integration and device/PWA verification. Existing production data not accessed or changed.
