# MAKRON — Shared Power. Greater Possibilities.

Industrial machine-sharing marketplace for Bangladesh. **This is a frontend prototype**: every company, listing, request, proposal, verification and figure is fictional demo data kept in the visitor's browser. Screens say so with "Frontend Prototype — Demo Data", "Illustrative Information", "Simulated Request" and "Demo Verification Status" notices.

## Open it
- **No installation:** double-click `MAKRON.html` (Chrome, Edge or Firefox), then use one of the one-tap demo buttons on the login page. The same file is kept at `../site/index.html` (outside this folder) for hosting or sharing, with its favicon and link-preview image beside it (see `tools/share-image/README.md`); `npm run build` updates both.
- **Static site:** `npm install`, `npm run build`, then serve `web/dist/` with any static server. `npm run dev` rebuilds on every change and serves it at http://127.0.0.1:8000.

Data is saved in that browser's localStorage only. **Reset demo** (top bar, or Settings) restores the original data.

## Demo accounts (one tap, no password)
| Button | Account | Lands on |
|---|---|---|
| Provider Demo | Bengal Precision Works (equipment owner) | `#/owner/overview` |
| Renter Demo | Padma Metal & Engineering SME | `#/sme/overview` |
| Admin Demo | Platform Administrator | `#/admin/overview` |

The role switch in the top bar and in each workspace's side menu changes account without losing data, so a request sent as the renter appears straight away in the provider's Rental Requests. The original MAKRON sample accounts (for example `provider@makron.demo`) are still in the data and reachable from the admin pages.

## Workspaces
**Provider** (`#/owner/…`): Overview · My Equipment · Add Equipment · Rental Requests · Partnership Proposals · Asset Utilization · Company Profile · Settings. Earlier MAKRON tools (active rentals, agreements, payments, earnings, depreciation, maintenance, analytics, notifications, reviews) are under **More tools**.

**Renter** (`#/sme/…`): Overview · Explore Equipment · Saved Equipment · My Requests (All / Fixed Rental / Partnerships) · Partnership Proposals · Profile · Settings, plus More tools.

**Admin** (`#/admin/…`): Overview (six verification statistics) · Provider Verification · Renter Verification · Settings. Each verification page has separate Pending and Approved lists, a details view, a checklist before approval, and confirmations for approve, reject and request-information. Statuses: Pending, Under Review, Approved, Rejected, Additional Information Requested. The details view can open the company's own profile (a demo sign-in) to show the result from its side. Earlier admin tools are under More tools.

Shared pages: the public marketplace (`#/explore`), machine details with **Fixed Rental** and **Production Partnership** panels, the rental request form (`#/machines/:id/rent`), the partnership proposal form (`#/machines/:id/propose`) with a live revenue / profit-share calculation, and request and proposal pages (`#/requests/:id`, `#/proposals/:id`) with a status tracker and history.

## Demo data
- 28 marketplace listings in 9 equipment categories: MAKRON's original machines plus the reference catalogue (Bengal Precision Works, Delta Polymer, Apex Textile, Metro Metal Works, Coastal Packaging).
- Rental requests REQ-2026-101 to 103 and partnership proposals PRP-2026-201 to 203; codes for new records continue from there.
- Asset utilization for Bengal Precision Works: CNC Milling 80% / 20%, CNC Turning Lathe 45% / 55%, Hydraulic CNC Press Brake 30% / 70%, Precision Surface Grinder 65% / 35%. These are illustrative; no live machine monitoring is connected.
- Partnership maths: direct costs = raw materials + labour + electricity/operating + other agreed costs; profit = revenue − direct costs; owner share = revenue × % (revenue share) or max(profit, 0) × % (profit share). Money is kept in whole paisa.

## Demonstration journeys
| | Journey |
|---|---|
| A | Provider adds equipment (with image, fixed rental and partnership) → it appears in My Equipment and the marketplace, and the Overview count rises |
| B | Renter searches "CNC", filters by location, requests a fixed rental with an estimate → provider approves → renter sees Approved |
| C | Renter proposes a production partnership with a live share calculation → provider accepts (or negotiates or rejects) → renter sees the new status |
| D | Admin approves a pending provider with the checklist → it moves to Approved Providers, statistics update, its company profile shows Approved |
| E | Same for a pending renter |
| F | Provider reviews Asset Utilization and uses Adjust Terms → availability and rate update |

## Tests
- `npm test` — the simulated data layer (money rules, catalogue, role switching, seed records, rental and partnership workflows, terms, verification, settings).
- `npm run e2e` — journeys A–F in a real browser against `MAKRON.html` (needs Playwright with Chromium: `npm i -D playwright && npx playwright install chromium`). Run `npm run build` first.
- `npm run typecheck` — TypeScript.

## Structure
- `web/src/main.tsx` routes and layout; `lib.tsx` shared helpers; `styles.css` the design system and both themes; `bn.txt` all Bangla interface text (English text is the key; `build.mjs` turns it into `i18n.ts`).
- `web/src/owner.tsx`, `sme.tsx`, `verify.tsx`, `partner.tsx`, `settings.tsx`, `ui.tsx`, `charts.tsx` — the provider, renter and admin workspaces, the rental and partnership flows, settings, shared interface pieces and charts.
- `web/src/demo/` — the simulated data layer that stands in for a backend: `server.ts` (rules and routes), `seed.json` (original MAKRON data), `extra.ts` (reference catalogue, demo accounts, requests, proposals and verification records), `bot.ts` (rule-based visitor assistant).
- `web/public/images/equipment/` — machine photographs and `credits.csv`.

The earlier Flask server, database and PDF generator were removed to keep this a frontend-only prototype. They are in the git history (commit `2e02820`).

## Not included (by design)
No backend, real authentication or database; no real company verification, payments, transactions or contracts; no real messaging or cloud uploads (files picked on a device stay in the browser); no AI or machine learning (matching and the visitor assistant are rule based). Bangla wording should be reviewed by a native speaker.

## Photos and fonts
Machine photos come from Wikimedia Commons under the licences listed in `web/public/images/equipment/credits.csv`, or were supplied by the project owner (marked NOT VERIFIED there). They show the same kind of machine, not necessarily the exact model listed. A listing without a photo shows an illustration. The two Helvetica Now stylesheet links come from the owner's interface; check you are licensed to use that font. Without them, Helvetica or Arial is used.
