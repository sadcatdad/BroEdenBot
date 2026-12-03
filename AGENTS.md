# Dashboard validation

For changes to The Garden dashboard:

- Use `static_asset_url` for bundled CSS, JavaScript, and images. Load page styles and deferred scripts through `page_assets`; preserve shared CSS order.
- Check affected pages and shared navigation in a real browser at desktop and mobile widths. Check key controls, failed requests, JavaScript/CSP console errors, and horizontal overflow.
- Exercise status/form changes through their save and validation paths. Preserve CSRF, live permission checks, ownership, revision history, and private-data boundaries.
- Run appropriate regression tests and `git diff --check`. Update `README.md` for behavior, permission, configuration, or deployment changes.
- After deployment, verify the running release, public asset HTTP/MIME/content hashes through the cache, and bot/dashboard health. Local tests alone do not establish a live fix.
- Use the self-hosted deployment workflow. The bot is no longer hosted on Railway.

# Engineering and UI conventions

- Reuse the dashboard layout shell, shared components, and spacing and color tokens. Put reusable styles in bundled stylesheets.
- Format timestamps with the shared display formatter. Map stored identifiers and database values to readable labels at the presentation boundary. Preserve machine values in form submissions and API responses.
- Use consistent capitalization for feature names, headings, buttons, and badges. Stretch grid cards within each row and align their actions at the bottom.
- Verify desktop, tablet, and mobile layouts. Keep wide tables scrollable within their containers and navigation keyboard accessible.
- Validate external inputs and API payloads before mutation. Handle expected failures with actionable feedback, preserve entered values where practical, and log unexpected errors without exposing private data.

## Dashboard density

- Use the shared section gap (1rem), card padding (.875rem), and dense row padding (.375rem vertically). Keep one subtle 1px border per surface. Group related statuses in one strip and keep diagnostic details behind a labeled disclosure.
- Put primary content and the common search/status controls above the desktop fold. Collapse advanced filters by default, reopening them when a saved query uses them.
- Mark numeric metrics and table counts with the shared number style. Group large counts with thousands separators. Reserve room for the full value, truncate long keys first, and expose their full text.
- Use bounded thumbnails, a two-column inline metadata list and bottom-aligned actions in template galleries. Check two complete rows at 1440 × 900. Reflow strips and action rows on narrow screens while keeping buttons and keyboard focus usable.
- Render persistent on/off settings with a labeled native checkbox and `role="switch"`. Use the shared switch styling and verify both values through save and reload. Use checkboxes for selecting items or confirming a single action.
- Use divided rows for feature catalogs and the shared metric strip for counts. Put occasional maintenance forms in labeled disclosures so member records and search appear first. Validate populated detail pages, editor tabs and empty states at desktop, tablet and phone widths.
