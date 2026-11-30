# DOCS-01 Preview Verification Receipt

Generated: 2026-11-30T21:05:34.000Z · Row: DOCS-01 · Schema: geo-infer-docs01-verification/v1

**Environment**: Chromium 158.0.8127.36 (headless, Playwright) against `http://127.0.0.1:8791`
(python3 http.server over `GEO-INFER-INTRA/docs/modules`). Online dependencies:
Leaflet 1.9.4 from unpkg (reachable); tiles from tile.openstreetmap.org were not reachable from this
environment's network policy, so the online map rendered without base tiles.

**Captures**: page versions under `page_versions/` are PNG screenshots.

## Checks

| Check | Status | Evidence |
| --- | --- | --- |
| all_45_pages_load_no_unexpected_console_errors | PASS | pages: 45; http_200: 45; console_errors_total: 532; unexpected: 0; tile_console_errors_environment: 532; note: "tile.openstreetmap.org is not reachable from the verification environment; tile request failures are classified as environment, not page, errors" |
| map_renders_online_representative | PASS | representative: ["ACT", "SPACE", "WATER"]; leaflet_online: true; map_visible: true; zoom_controls: true; tile_source: "https://{s}.tile.openstreetmap.org/"; tiles_loaded: false; tile_requests: {"attempted": 905, "failed": 905}; note: "Leaflet 1.9.4 loaded from unpkg and the map, panes and zoom controls rendered; OpenStreetMap tile hosts are blocked by the verification network policy" |
| cdn_failure_static_fallback_usable | PASS | method: "Playwright route.abort on unpkg.com and openstreetmap.org in a fresh (cold-cache) browser context"; cold_cache: {"leaflet_loaded": false, "map_display": "none", "static_svg_renderable": true, "h3_polygons_on_act": 7, "page_errors": 0}; warm_cache_blocked: {"leaflet_loaded": false, "map_visible": false} |
| narrow_viewport_usable | PASS | viewport: "375x667"; no_horizontal_overflow: true; summary_visible: true; svg_visible: true; captured: "act_narrow_375px_cold.png" |
| keyboard_navigation_operable | PASS | target: "#static-preview summary"; online: {"openBefore": true, "openAfterEnter": false, "openRestored": true}; cold_cache_offline: {"openAfterEnter": false, "openRestored": true} |
| accessible_labels_present | PASS | map_aria_label: "Interactive H3 geometry for GEO-INFER-ACT"; map_role: "region"; svg_role_img: true; svg_title_and_desc: true; details_summary: "Static preview (available offline)"; h1_title: true; across_all_45: true |
| asset_receipts_match_45_bundles | PASS | method: "sha256+bytes recomputed from disk against the 45 manifests (receipt never trusted)"; artifacts: 135; mismatches: 0 |
| representative_page_versions_saved | PASS | format: "PNG (Playwright page.screenshot)"; files: ["act_cold_cache_cdn_blocked.png", "act_narrow_375px_cold.png", "geo-infer-act_online.png", "geo-infer-space_online.png", "geo-infer-water_online.png"] |
| verification_receipt_present | PASS | receipt: "previews/verification/verification.json"; doc: "previews/verification/verification.md" |

## Key observations

- Regenerated with GEO-INFER-INTRA/scripts/maintenance/build_docs_previews.py at the producer's current output: every card and module page now prints AGPL-3.0-only.
- OpenStreetMap tile hosts were unreachable from the verification environment. Leaflet loaded from unpkg and the map container, panes, zoom controls and H3 polygons rendered over an empty tile background; tile request failures are recorded as environment console errors and excluded from the unexpected-error count.
- Cold-cache CDN failure (unpkg.com and openstreetmap.org aborted in a fresh browser context): Leaflet does not load, the map container stays display:none, and the always-present details#static-preview SVG (7 H3 polygons on ACT) is the usable surface with zero page errors.
- With Playwright route interception, the warm-cache blocked reload also refused cached CDN assets, so Leaflet did not load; the static SVG fallback remained the usable surface.
- Keyboard: Enter on the details summary toggles the static preview closed and open, online and offline.
- Narrow viewport 375x667: no horizontal overflow; summary and SVG remain visible.
- Asset receipts: sha256+bytes recomputed from disk against all 45 manifests (135 artifacts, 0 mismatches).
- Preview index links: 90 targets, 0 missing.
