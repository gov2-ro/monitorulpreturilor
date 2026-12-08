# Brief from Zeus: Pinz on the price analytics site, from the CDN

Date: 2026-12-08. From: zeus-0812 (Opus). For: a session of this project (Opus reviews, Sonnet builds).
This brief is not an approval for a push or a deploy. Those need the owner's yes in your session.

## Context

- Pinz is a notes and highlights widget (`github.com/pax/pinz`, Apache-2.0). Visitors add page notes, element notes and text highlights. The notes stay in the visitor's browser. Feedback goes out through the visitor's email app.
- The owner wants Pinz on all gov2.ro sites, loaded from jsDelivr with an exact version (owner decision, 2026-12-08).
- Pinz `v0.1.0` is live: `https://cdn.jsdelivr.net/gh/pax/pinz@v0.1.0/dist/pinz.js` answers 200 with `access-control-allow-origin: *` (Zeus check, 2026-12-08).
- Model install: civtech.gov2.ro, commit `3fda41c` in `~/devbox/gov2/awesome-civetch` (`scripts/common.py`: `PINZ_VERSION`, `PINZ_SRC`, `with_pinz()`). Read it before you start.
- Pinz docs: `~/xdev/t/pinz/README.md` (attributes, warning box) and `~/xdev/t/pinz/docs/recipes/civtech.gov2.ro.md` (SPA navigation, test steps).
- The site is the analytics site (`scripts/deploy-analytics.sh`).
- Do not run `analytics/update.sh` and do not touch the VPS `retention.lock`. That order waits for the owner, and Pinz does not need it.

## Task

1. Find every template or generator that writes the HTML pages of the site. Do not edit generated pages by hand.
2. Add this script tag before `</body>` on every page. Keep the version in one constant, so that an update is a one-line change.

   ```html
   <script src="https://cdn.jsdelivr.net/gh/pax/pinz@v0.1.0/dist/pinz.js" defer
     data-site="preturi"
     data-root="SELECTOR"
     data-email="cancelarie@gov2.ro"></script>
   ```

   - Use the exact version `@v0.1.0`. Never `@latest` and never a range.
   - `data-site="preturi"` is fixed (Zeus key list). Do not choose another value.
   - Choose `data-root`: a CSS selector of the main content, the same on all pages. The default is `main`, else `body`. If the site hides and shows several roots, select the visible one (civtech: `main:not([hidden])`).
   - **`data-site` and `data-root` are fixed after launch.** A change orphans the notes of all visitors. Record both values and the reason for `data-root` in your activity log.
   - Add `data-lang` only if the pages have no `<html lang>`.
3. If the site changes pages with `history.pushState`, call `window.Pinz && window.Pinz.refresh()` after each view change.
4. If the site sends a Content-Security-Policy (header or `<meta>`), allow `https://cdn.jsdelivr.net` in `script-src` and `style-src`. If a test forbids external scripts, allow only the exact Pinz URL.
5. Test in a browser on a local server:
   - The launcher shows. A page note and an element note save. The badge counts them.
   - After the first launcher click, a text selection opens the highlight toolbar.
   - In the network tab, `pinz.js`, `pinz-annotate.js`, `pinz-list.js`, `pinz-markers.js`, the `chunk-*.js` files and `penciled.css` load from `cdn.jsdelivr.net`.
   - The console shows no errors.
6. Run the project's full test suite. Commit locally. Update your backlog and activity log.

## Report

Tell zeus-0812 in at most 5 lines: the commit, the `data-root` value, the test result, and what waits for the owner (the push or deploy).
