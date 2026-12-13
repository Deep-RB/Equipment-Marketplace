# MAKRON Django build — roadmap

Each phase is built on its own git branch, on top of the previous one, and reviewed before the next starts.
Reference for every phase: the prototype in `makron/` (open `site/index.html` and use its demo buttons) and the
old Flask schema (`git show main:makron/server/db.py`).

| # | Phase | Status | Branch |
|---|---|---|---|
| 0 | Setup & design system | **Done** | `phase-0-setup` |
| 1 | Accounts & roles | **Done** | `phase-1-accounts` |
| 2 | Company profile, admin verification & admin panel | **Done** | `phase-1-accounts` |
| 3 | Equipment (provider) | **Done** | `phase-1-accounts` |
| 4 | Public marketplace | **Done** | `phase-1-accounts` |
| 5 | Fixed rental workflow | **Done** | `phase-1-accounts` |
| 6 | Production partnership workflow | **Done** | `phase-1-accounts` |
| 7 | Payments, agreements & earnings | **Done** | `phase-1-accounts` |
| 8 | Dashboards & analytics | **Done** | `phase-1-accounts` |
| 9 | Reviews, disputes, notifications, assistant | **Done** | `phase-1-accounts` |
| 10 | Bangla review & polish | **Done** | `phase-1-accounts` |
| 11 | Tests & go-live | **Done** (deploying waits for a server) | `phase-1-accounts` |

## Phase 0 — Setup & design system (done)

- Django 5.2 project: `config/` settings read from `.env` (SECRET_KEY required unless DEBUG; SQLite by default, PostgreSQL/MySQL via `DB_ENGINE`; `HTTPS_ONLY` for production cookies/redirects), time zone Asia/Dhaka.
- Design system: the prototype's `styles.css` copied unchanged as `static/css/makron.css`; Django-only additions in `static/css/site.css`. Light and dark themes (saved in the browser, set before first paint), logos for both themes.
- Layout: top bar (transparent over the home hero, solid on scroll), full-screen menu, page banners, footer, phone tab bar, flash messages, 404/500 pages.
- Public pages: Home (scrubbed hero video, typewriter, pills, sections), Industries, How it works, About, Contact.
- Placeholders that named their phase: Explore until Phase 4; Login and Register until Phase 1.
- English/Bangla: language switch in the top bar (cookie `makron_lang`); `manage.py build_bn` turns `locale/bn.txt` + `bn_extra.txt` into Django's catalog; `manage.py check_bn` lists untranslated text; `num` template filter shows Bangla digits.
- Tests: 13 (pages, language switch, Bangla catalog complete and up to date).

## Phase 1 — Accounts & roles (done)

- `apps.accounts`: custom `User` (email login, `name`, `phone` stored as 01XXXXXXXXX, `role` provider / renter / admin, `email_verified_at`, `phone_verified_at`, `is_demo`). `createsuperuser` makes a platform administrator.
- Sign-up (`/register/`, `?role=provider` pre-selects): role cards, name, phone, email, password with Django's validators; signs in and emails a code.
- Login (`/login/`, safe `?next=`): 5 failed tries per email or 30 per IP in 15 minutes blocks further tries (cache based); a suspended account (`is_active` off) is told so only when the password is right. Logout is POST only.
- Password reset by email link (one day); not for administrators or demo accounts.
- Verification (`/account/verify/`): 6-digit codes, 10 minutes, 5 wrong tries, one new code a minute, only a keyed hash stored (`ContactCode`). Email now; phone through `SMS_BACKEND` (`console` for development, a real gateway later). Changing the phone number clears its verification.
- `apps.workspace`: `/owner/…`, `/sme/…`, `/admin/…` with the prototype's side menus (`menus.py`; unbuilt sections show which phase brings them), `/dashboard/` goes to your own workspace, other roles get a 403 page pointing home. Overview: checklist for providers/renters; account counts and recent sign-ups for administrators. Settings: name, phone, password.
- Demo: `manage.py seed_demo` + `DEMO_MODE=1` → one-tap buttons on the login page and a role switch in the demo bar. System check `accounts.W001` warns when on with `DEBUG` off.
- Header shows Dashboard / Logout when signed in; phone tab bar changes per role.
- Tests: 52.

## Phase 2 — Company profile, admin verification & admin panel (done)

- `apps.companies`: one `Company` per provider or renter (industry, registration and licence numbers, CAAB yes/no and number, address, contact, logo; renters also record production needs). Statuses: Not submitted, Pending, Under Review, Additional Information Requested, Approved, Rejected; every change is logged as an `Event` with who, when and the note.
- Documents (registration certificate, trade licence, CAAB, address proof, ID, other): PDF/PNG/JPG checked by content, 5 MB; stored in `PRIVATE_MEDIA_ROOT` and served only to the company and administrators (`Content-Security-Policy: sandbox`, no caching). Registration certificate required, CAAB certificate too when CAAB applies.
- Company flow: fill details → upload → "Send for verification". Changing an identity field (name, registration, licence, CAAB, address) after sending or approval sends the company back for review.
- Admin review: provider and renter queues (server-side DataTables), All companies, company page with documents (accept / reject one by one), checklist, approve / request information / reject or revoke, history; emails the company on each decision.
- **Admin panel** (`apps.panel`, the user's request in Phase 2): users (add with an emailed password link, edit, role, verification flags, suspend, delete; protections for one's own account and the last administrator), edit any company and its documents, industries & categories (moved from code into the database; Phase 3 only adds machines), site content (hero buttons, home sections, steps, reasons, FAQ, page banners, English + Bangla), platform settings (contact details, footer, social links). Django's admin is off unless `DJANGO_ADMIN=1`.
- Select2 and DataTables from cdnjs with pinned versions and SRI, only on pages that use them, themed for light and dark.
- Demo: `seed_demo` also creates 8 fictional companies with sample PDFs in every status.
- Tests: 112.
- **Matched to the prototype afterwards** (the user's request: where the Deep prototype already designs an admin screen, use its design): menu Overview / Provider Verification / Renter Verification / Settings with the rest under More tools; overview, queues (per-tab columns, Approve / Request information / Reject / Revoke dialogs), All companies (status menu, companies open in place), Users, Machine Listings, Categories and Settings (account + Platform settings with the new cancellation policy) follow `admin.tsx` and `verify.tsx`. Site content, user add / edit, company edit and industries editing stay as MAKRON's own.

## Phase 3 — Equipment (provider) (done)

- `apps.machines`: `Machine` belongs to a company and a machine type (category; its industry comes from the category). Specifications (maker, model, year, function, capacity, condition, power, operator, safety, inspection, requirements), availability (Available / Limited / Currently unavailable), usage (on-site, off-site or both), rental length in days, fixed rental (price per hour, day or month, stored in paisa) and/or production partnership (revenue, profit or either, owner's share %), the six agreement terms (standard text when left blank), optional asset details for depreciation (Phase 7).
- Photos: up to 6 uploads (JPG / PNG / WebP, 5 MB, checked by Pillow) or one of 22 bundled Wikimedia Commons photos of the same machine type, shown with its credit. The 6 prototype photos marked NOT VERIFIED are not used. Machines without a photo show their industry's drawing.
- When a listing is in the marketplace: approved, published, not removed, company verified, account active (`Machine.objects.listed()`). Listings of an unverified company are drafts and appear once it is verified. New listings wait for an administrator unless "New machine listings need administrator approval" is off in Platform settings; editing a rejected listing sends it back.
- Provider pages: My Equipment (change availability in place, publish / hide, edit, remove = soft delete), Add / Edit Equipment, a calendar per machine (FullCalendar 6.1.22: select days to block them for maintenance or personal use; blocks cannot overlap or start in the past), maintenance log per machine and for all machines (the newest date becomes Last Service; renters see date and description, not cost).
- Admin: Machine Listings (server-side DataTable with status filter, menu count of waiting listings), approve / reject with a note / withdraw approval on the machine page; the provider gets an email.
- Catalog: machine types the demo needs were added (CNC Machining, Sheet Metal Forming, Grinding & Finishing, Laser Cutting, Surface Finishing, Offset Printing). Industries & categories show how many machines use them.

## Phase 4 — Public marketplace (done)

- Explore (`/explore/` and `/sme/explore/`): search across name, maker, model, function, type, industry, company and place (every word must match); filters for industry, machine type, city or district, availability, access model, usage, price per day (hourly ×8, monthly ÷30), capacity, condition, dates (leaves out machines blocked on those dates); sorts Recommended (prototype's rule), price low/high, newest; 12 per page; filters live in the address so a search can be shared. On phones the filter box folds.
- Machine page: gallery with photo credit, specifications, maintenance history, rental conditions, Fixed Rental and Production Partnership panels with their request buttons, availability calendar, provider profile, more from the same provider. Owners and administrators see the listing state; others get 404 for a machine that is not in the marketplace.
- Renters: save / unsave machines (Saved Machines page, with a note when a saved machine left the marketplace); renter overview suggests machines from their own industry. Provider overview: machine counts and newest listings. Admin overview: listing counts.
- Home page: "Machines available now" (6, recommended order); industry tiles link to Explore filtered by industry.
- Money shown with the `money` filter (৳, lakh grouping, Bangla digits on Bangla pages); dates show Bangla digits too.
- Demo: `seed_demo` adds Apex Textile and Coastal Packaging and 12 machines from the prototype (10 in the marketplace, one waiting for approval, one draft of an unverified company), blocked dates, maintenance records and saved machines.
- Tests: 155.

## Phase 5 — Fixed rental workflow (done)

- `apps.rentals`, following the prototype (`request.tsx`, `partner.tsx`, `owner.tsx`, `sme.tsx`, `demo/server.ts`): `Rental` (dates, usage, business details, unit and price at request time, total in paisa), `Event` history, versioned `Agreement` (a snapshot of both companies, the machine, dates, price, payment terms, the machine's responsibilities and the platform cancellation policy), `Payment` schedule and `Message` thread.
- Request form (`/machines/<id>/rent/`, renters only): dates within the machine's minimum and maximum, on-site / off-site as offered, business details filled from the company; live estimate (hourly × 8 hours × days, daily × days, monthly × started 30-day blocks), worked out again on the server. Dates booked or blocked are refused.
- Statuses: Pending → Under Review → Negotiation → Approved → Payment Pending → Confirmed → Active → Completed, or Rejected / Cancelled. The provider marks under review, approves, rejects with a reason, asks a question, or proposes other dates and price (the renter accepts or rejects). Approval creates agreement version 1; the provider can revise the terms (a new version both accept again). Both companies must be verified to accept. Both acceptances create the payment schedule: on-site 40% before start and 60% after the work, off-site 100% before collection.
- Payments: the provider confirms money received (method and reference); in demo mode the renter can also record a demo payment. When everything due before the start is paid the rental is Confirmed and books the machine's dates; the provider starts it and marks the work completed, which makes the balance due. Receipts, payment pages and earnings came in Phase 7.
- Cancelling: either company before payment, with a reason; after payment only an administrator (unpaid amounts become void; refunds are not automatic).
- Request page `/requests/<id>/`: status tracker, details, proposal, provider actions, agreement with acceptance state and PDF download (`/requests/<id>/agreement.pdf`, written without a library, English), payments, start / complete, cancel, status history, messages. The other company gets an email on every change.
- Lists: provider Rental Requests (filters, Approve / Negotiate / Reject dialogs), renter My Requests (status filter), Active Rentals for both, admin Rental Requests (server-side DataTable). Overviews show request counts and the newest requests.
- Machines: calendars show requested, reserved and rented dates; blocks cannot overlap a booking; a listing with an approved or running rental cannot be removed, and removing one declines its open requests.
- Demo: `seed_demo` adds 7 rentals between the demo companies, one at each stage.
- Tests: 192.

## Phase 6 — Production partnership workflow (done)

- `apps.partnerships`, following the prototype (`partner.tsx`, `owner.tsx`, `sme.tsx`, `demo/server.ts`: proposals). A renter proposes a production project instead of paying rent: business and project details (product, quantity and unit, duration, dates), revenue share or profit share (only the model the owner accepts), owner %, estimated revenue and the four direct-cost lines. A live calculation shows revenue, costs, profit, the owner's share and what remains for the renter; the server checks again (share between 0 and 100%, costs below revenue for profit share, dates).
- Statuses: Pending Review → Under Review → Negotiation → Approved, or Rejected / Withdrawn. The owner marks under review, asks to negotiate (a note is required), rejects or accepts; the renter revises (share, revenue, costs, dates; back to Pending Review) or withdraws. Every step is in the history and emailed to the other company.
- Accepting makes a partnership rental (same request page as fixed rentals) at Approved with agreement version 1: provider percentage, calculation method, payment date, reporting, estimated share, plus the machine's responsibilities and the cancellation policy; PDF "Production Partnership Agreement". Both companies accept; there is no advance, so it goes straight to Confirmed, then Active and Completed. The proposal shows Completed or Cancelled when its rental does.
- After the work the renter submits the production report (revenue for a revenue share, profit for a profit share, with notes); the owner confirms it, which makes the owner's share a due payment, or sends it back for correction. The share is recorded paid like any rental payment.
- Lists: owner Partnership Proposals (counts, filters, Accept / Request Negotiation / Reject dialogs), renter Partnership Proposals, and My Requests now lists fixed requests and proposals together (All / Fixed Rental / Partnerships). Overviews: provider "Active Partnerships" and recent proposals; renter totals over requests and proposals. Fixed-rental lists leave partnership rentals out; Active Rentals and the admin table include them.
- Removing a listing declines its waiting proposals. Admin tables now escape plain text (a company name could otherwise run as HTML in an administrator's browser).
- Demo: `seed_demo` adds 7 proposals to the Provider demo's machines, one at each stage (one partnership active, one completed with a report waiting for confirmation).
- Tests: 209.

## Phase 7 — Payments, agreements & earnings (done)

- `apps.finance` (no tables of its own), following the prototype's More tools pages (`dash.tsx`: Payments, Agreements, Analytics for earnings, Depreciation and Suggest; `admin.tsx`: agreements, payments) and its maths in `demo/server.ts` (`depreciation`, `price-suggestion`, `analytics`), checked against it number for number.
- Payments (provider and renter): demo banner, paid / due now / due after the work, every payment with its status and reference. The renter can record a demo payment and the provider can confirm money received from the list itself; both come back to the list.
- Receipts: a PDF for every paid payment (receipt number `RCT-YYYY-NNN`, reference, amount, type, method, date, rental, payer and payee), from the payments list and the request page. In demo mode it says no real money was charged; otherwise that the payment was made outside MAKRON and only recorded there. English only, like the agreement.
- Agreements (provider and renter): the latest version of each rental's agreement with both acceptances and the PDF. Older versions stay downloadable (`agreement.pdf?v=N`).
- Earnings (provider): money received in a period (default the last 90 days, at most about three years), maintenance spending in the same period and a month-by-month chart. Changing a date reloads the page.
- Machine Depreciation (provider): pick a machine; original price, annual and monthly depreciation, accumulated depreciation, book value, remaining life, age and maintenance spending, the year-by-year book value (future years faded), "Update asset information", and the Rental Price Suggestion (daily, hourly = daily ÷ 8, monthly = daily × 26) with a link to the listing.
- Admin: Agreements (every version) and Payments, both server-side tables.
- Demo: `seed_demo` adds three finished, fully paid rentals in earlier months, so Earnings and the receipts have history.
- Tests: 230.

## Phase 8 — Dashboards & analytics (done)

- `apps.analytics` (no tables of its own), following the prototype's `owner.tsx` (OwnerOverview, Utilization, AdjustTerms), `sme.tsx` (SmeOverview), `dash.tsx` (Analytics), `admin.tsx` / `public.tsx` (ImpactStats, the impact page) and `charts.tsx`, with the maths of `demo/server.ts` (`utilization`, `analytics`, `impact`, `overview`, `activity`) rounded the way JavaScript does.
- Charts as in the prototype: plain HTML marks drawn by the server (stacked utilization bars, grouped columns by stage), a legend, hover and keyboard tooltips and a "Show table" switch (`static/js/charts.js`); without JavaScript they still read.
- Provider overview: the five totals (listed, available, pending requests, active partnerships, illustrative rental revenue), the equipment portfolio, "Rental and partnership activity" by stage, an asset utilization preview, recent requests and proposals and a recent activity feed. Replaces the Phase 3 tiles.
- Renter overview: the totals, Find Equipment search, Saved Equipment, "Request Status Overview", Partnership Overview, Recent Activity and the newest requests and proposals. Replaces "Machines you might need".
- Asset Utilization (provider): each machine's booked days (confirmed, active or completed rentals) over the last 90 days. Unlike the prototype there are no illustrative figures: the notice says so. Average, highest, most idle, interpretation at 60% / 40%, breakdown table and Adjust Terms per machine (availability, price, minimum days, partnership and owner share), which shows up in the activity feed.
- Analytics (provider): a period (default the last 90 days) with earnings, maintenance, machines registered / available / rented, booked and idle hours (8 a day; blocked days left out of available time), utilization rate, monthly revenue and utilization by machine.
- Platform statistics on the admin's Platform Analytics, the home page ("Platform Statistics") and the public SDG 9 Impact Dashboard (`/impact/`, linked from the menu and footer).
- Bangla: text with a % sign in templates now translates (Django looks it up with the sign doubled; `build_bn` writes that key too).
- Tests: 245.

## Phase 9 — Reviews, disputes, notifications & assistant (done)

- `apps.notifications`, following `dash.tsx` (Notifications) and `settings.tsx` (preferences): every update that already sent an email (rental and partnership steps, messages, verification decisions, listing decisions) is also kept in the app, with new ones for reviews, disputes and the administrators' queues. The unread count sits beside Dashboard; opening one marks it read; "Mark all as read". The administrator's Notifications page is MAKRON's own.
- Notification preferences in Settings (rental request updates, partnership proposal updates, verification status changes, new messages; administrators only verification). Each switch turns off both the notification and its email. Privacy: "Show my phone number to the other party"; when off, the provider sees "Hidden by privacy setting".
- `apps.trust`, following `trust.tsx`, `request.tsx` and `admin.tsx`:
  - Reviews of completed rentals, one per company per rental, with five scores (a provider rates care of the machine and the renter's reliability) and a written review that its author can edit or delete.
  - The machine page has "Reviews and Ratings" (average, 5-to-1 bars, sort, "Review your completed rental"). Ratings are also on machine cards, there is a "Highest Rated" sort, and the recommended order counts the rating. Only what renters wrote, and only visible reviews, count.
  - Disputes on the rental page: category, details and evidence (PDF, PNG or JPG, kept private), and a table of disputes and decisions. After payment, "Cancel this rental" becomes a cancellation request for an administrator, as in the prototype.
  - Workspace Reviews page ("Written by you" / "About you"). Admin Reviews (hide with a reason, restore, remove) and Disputes (status, refund status, resolution, cancel the booking).
- `apps.assistant`: the prototype's rule-based assistant (`chat.tsx`, `demo/bot.ts`, `bot.json`) ported to Python. It picks a sector, machine type, place, budget and on-site / off-site use, recommends only listed machines, opens Explore with those filters behind the chat, answers in Bangla when asked in Bangla, and keeps the conversation while moving between pages. It is hidden for administrators. Questions are logged with emails and long numbers masked and no account; the admin's Chat Assistant page shows the outcomes, sectors and recent questions.
- Not built: the prototype's Smart Machine Matching (`/match`) and Nearby Factory Finder (`/map`) pages; they are outside the Phase 9 plan.
- Tests: 281.

## Phase 10 — Bangla review & polish (done)

- One set of themed widgets on every page, set up by `static/js/ui.js` (it replaces the separate setup in `workspace.js` and `machine.js`):
  - **Select2** on every dropdown (filters, forms, dialogs, table rows), in MAKRON's colours in light and dark, with search for long lists, a check mark on the chosen item and compact menus that stay on screen. Choosing an item still auto-submits filters and reloads server-side tables.
  - **DataTables** on the remaining list tables (documents, block dates, maintenance, payments, disputes, recent requests and proposals, assistant questions), with dates and amounts sorting correctly. Short lists hide paging and search.
  - **FullCalendar** with a Month / List switch, Bangla months, weekdays and digits, short Bangla weekday names, a toolbar that stacks in narrow cards, tooltips and themed popovers. Picking days on the provider's calendar fills the "Block dates" fields.
  - **flatpickr** date pickers for all date fields: Bangla months and digits on Bangla pages, start / end pairs (the end cannot be before the start), Backspace clears, and phones keep their own date picker.
- `apps/core/vendor.py` is the one list of pinned cdnjs files with SRI hashes and of the widgets' words in the page's language. `base.html` writes the tags a view asks for (`uses_select2`, `uses_datatables`, `uses_calendar`, `uses_datepicker`) before MAKRON's styles, so the theme wins; `ui.js` fetches any other library only when a page needs it. Without JavaScript every control stays the plain HTML one.
- Bangla review: every page was checked in Bangla as a visitor, provider, renter and administrator. Fixed: dates, years and file sizes that kept Latin digits, review score choices, an English line on the home hero, the "Withdraw …?" word order, and multi-line template comments (one of them showed on the admin's verification page). Terms checked against the prototype: রিভিউ for ratings, পর্যালোচনা for an administrator's check.
- Tests: 292.

## Phase 11 — Tests & go-live (done)

- **Production settings** (all from `.env`, blank values mean the default): WhiteNoise serves static files with hashed names, gzip and a year's caching; a cache shared by every worker (`CACHE_BACKEND`, `db` by default with `DEBUG=0`); HTTPS redirect, secure cookies and HSTS behind `HTTPS_ONLY=1`; the visitor's real address behind nginx (`TRUSTED_PROXIES`); SQLite in WAL mode with a lock wait; persistent PostgreSQL / MySQL connections; error emails to `ADMINS`; console and optional rotating log file.
- **Security:** a Content Security Policy on every page (scripts only from this site and cdnjs; the last inline script moved to `static/js/theme.js`), a Permissions Policy, HttpOnly CSRF cookie, pages cannot be framed. New limits: 10 sign-ups an hour per network, password-reset emails (10 an hour per network, 3 per address, without telling the requester), 30 assistant messages a minute.
- **Pages:** friendly 400, 403 and "This form has expired" (CSRF) pages in English and Bangla, `/health/` (database and cache, 200 or 503) for uptime monitors, `robots.txt` (workspaces and account pages kept out), `sitemap.xml` (public pages and every listed machine), `/favicon.ico`.
- **`manage.py check --deploy`** also checks MAKRON's own settings: per-worker cache, emails not sent, HTTPS off, SMS codes in the log, the demo contact address, no `ADMINS`, and (an error) company documents inside a public folder.
- **`manage.py backup`**: one zip with the database (SQLite copied safely while the site runs; fixtures for PostgreSQL / MySQL), company documents, uploaded photos and a manifest; keeps the newest 14.
- **Deployment:** [`docs/DEPLOY.md`](DEPLOY.md) (Ubuntu, gunicorn, nginx, Let's Encrypt, backups and restore, monitoring, updating, go-live checklist) with ready files in `deploy/` and `requirements-production.txt`.
- Checked with `DEBUG=0` in the browser: hashed and compressed static files, no Content Security Policy violations, Select2 / DataTables / FullCalendar / flatpickr from cdnjs, Bangla, sign-in with the database cache, error pages, health, robots and sitemap. Fixed on the way: table sort hints for screen readers were still English (DataTables 2 renamed them).
- Tests: 335 (96% of the code), each test with an empty cache. They include loading the production settings in a separate process and `check --deploy` passing on them.

## Decisions still open

- **SMS gateway** for phone verification (and later notifications): pick a Bangladesh provider, then add its backend in `apps/accounts/sms.py`. Until then phone numbers are collected but not verified in production.
- **Email sending** in production: SMTP account (`EMAIL_HOST`, …) needed before launch.
- **Server and domain:** where MAKRON runs (a VPS following `docs/DEPLOY.md`, or a managed host) and its domain name.

- **Font:** the prototype loads "Helvetica Now" from a free font site; its licence is unclear, so the Django app does not load it and uses Helvetica / Arial (Noto Sans Bengali / Nirmala UI for Bangla). Add a licensed web font later if wanted.
- **Machine photos:** 6 prototype photos marked NOT VERIFIED in `credits.csv` are left out; add them only after checking their licences.
- **Uploaded machine photos** are public files under `MEDIA_ROOT` (`media/`, not committed): nginx serves them (`deploy/nginx.conf`) and `manage.py backup` includes them.
- **Bangla wording:** checked page by page in Phase 10; a native speaker's read before launch is still worth it.
- **Off-server backups:** `manage.py backup` keeps archives on the server; copy them elsewhere (rsync, cloud storage) once the host is chosen.
