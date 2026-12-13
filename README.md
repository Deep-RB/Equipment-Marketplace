# MAKRON — Shared Power. Greater Possibilities.

MAKRON is an industrial machine-sharing marketplace for Bangladesh: factories with idle machines rent them out (fixed rental or production partnership) to businesses that need them, and administrators verify the companies.

This repository holds two things:

| Folder | What it holds |
|---|---|
| repository root (`manage.py`, `config/`, `apps/`, `templates/`, `static/`, `locale/`) | **The Django app** being built phase by phase. See [`docs/ROADMAP.md`](docs/ROADMAP.md). |
| [`makron/`](makron/), [`site/`](site/) | The original frontend prototype (React, demo data only). Kept as the reference for design and behaviour. `site/index.html` opens on its own in a browser. |

## Run the Django app

Needs Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env        # then set SECRET_KEY (and DEBUG=1 for local work)
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

Open http://127.0.0.1:8000.

## Accounts

- **Administrator:** `.\.venv\Scripts\python.exe manage.py createsuperuser` makes a platform administrator (admin panel at `/admin/overview/`). Administrators change their password in Settings or with `manage.py changepassword`; the "Forgot Password" email is for providers and renters only.
- **Demo accounts:** `.\.venv\Scripts\python.exe manage.py seed_demo` creates the prototype's demo provider, renter and administrator. With `DEMO_MODE=1` in `.env` the login page shows one-tap buttons and a role switch. They have no password. **Never set `DEMO_MODE=1` on a real site**: `manage.py check` warns if it is on while `DEBUG` is off.
- **Emails** (verification codes, password reset) print in the server console while `DEBUG=1` and no `EMAIL_HOST` is set. **SMS** codes print in the console with `SMS_BACKEND=console`; with it empty, phone verification is switched off.

## Admin panel

Administrators manage everything from MAKRON's own panel at `/admin/` (not Django's default admin). Screens the Deep prototype already designs follow its design (menu, page names, columns, buttons, confirm dialogs); the extra screens are MAKRON's own.

| Menu | What it does |
|---|---|
| Overview | Provider and renter totals, pending and approved applications, recent verification activity (as the prototype). |
| Provider / Renter Verification | Pending, Approved and "Rejected / not submitted" tabs. Each row: View Details, and Approve (with the checklist), Request Additional Information or Reject / Revoke in a confirm dialog. The company gets an email about each decision. |
| Settings | Your account, then Platform settings: whether new listings need admin approval, the cancellation policy put in every rental agreement, the contact email; plus contact details, site text and social links. |
| More tools → All companies | Counts and a status menu; each company opens in place to start a review, accept or reject documents, approve with the checklist or reject. "View Details" opens the full page, where "Edit company details" changes it on the company's behalf. |
| More tools → Users | Role filter, Suspend / Restore. "Add user" and the edit page (name, email, phone, role, verification, delete) are MAKRON's own; you cannot change your own role, suspend yourself, or remove the last active administrator. |
| More tools → Machine Listings | Every listing with Approve and Reject (a reason is required); the provider gets an email. |
| More tools → Categories | Add a subcategory to an industry, edit or remove it; the industries list (icons, order, Bangla names) is below. Anything in use cannot be deleted, only hidden. |
| More tools → Rental Requests | Every rental, fixed and partnership; open one to follow it or cancel it, even after payment. Partnership proposals open read-only from their rental. |
| More tools → Agreements | Every agreement version, with both acceptance dates and its PDF. |
| More tools → Payments | Every payment (type, amount, status, reference) with its receipt once paid. |
| More tools → Platform Analytics | The prototype's platform statistics: factories, verified companies, shared machines, completed rentals, businesses supported, machine hours, idle capacity used and economic value, all counted from the database. The same figures are on the home page and the public SDG 9 Impact page (`/impact/`). |
| More tools → Reviews | Ratings by machine, then every review with its author and status: Hide (a reason is required; the author is told), Restore or Remove. |
| More tools → Chat Assistant | How the rule-based assistant is used: questions asked, outcomes, sectors asked about and the 50 newest questions. No account or network address is stored; emails and long numbers are masked. |
| More tools → Disputes | Every dispute and paid-rental cancellation request, undecided ones first. Decide each under the agreed terms: status, refund status, resolution, and optionally cancel the booking. Both companies are told. |
| More tools → Notifications | MAKRON's own page (the prototype only counts them): the administrator's notifications, such as companies waiting for verification and disputes needing review. |
| More tools → Site content | MAKRON's own: home page buttons, sections, steps, reasons, FAQ and page banners in English and Bangla. |

Django's built-in admin is off. A developer can turn it on at `/django-admin/` with `DJANGO_ADMIN=1` in `.env`.

**Machine photos** uploaded by providers are public files under `MEDIA_ROOT` (default `media/`, never committed); bundled photos are in `static/img/equipment/` with their Wikimedia Commons credits in `apps/machines/photos.py`.

**Dispute evidence** (PDF, PNG or JPG) is also stored in `PRIVATE_MEDIA_ROOT`, and only the two companies and administrators can open it.

**Company documents** are stored in `PRIVATE_MEDIA_ROOT` (default `private/`, never committed), never under `/media/`. They are served through a permission check to the company and administrators only. `manage.py backup` saves them with the database and the uploaded photos.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe manage.py test
.\.venv\Scripts\python.exe -m coverage run manage.py test; .\.venv\Scripts\python.exe -m coverage report
```

## Going live

[`docs/DEPLOY.md`](docs/DEPLOY.md) puts MAKRON on a Linux server (gunicorn, nginx, HTTPS, nightly backups) and ends with a go-live checklist; the server files are in [`deploy/`](deploy/). In short: `DEBUG=0`, a new `SECRET_KEY`, `HTTPS_ONLY=1`, real email settings, then `migrate`, `createcachetable`, `collectstatic`, `createsuperuser` and `check --deploy`. `/health/` answers for uptime monitors; `manage.py backup` writes a zip of the database, company documents and photos.

## Bangla translations

English text is the key. Bangla lives in two plain text files, one `English|Bangla` pair per line:

- `locale/bn.txt`: the prototype's translations (1,379 lines)
- `locale/bn_extra.txt`: lines added for the Django site; these win over `bn.txt`

After editing either file:

```powershell
.\.venv\Scripts\python.exe manage.py build_bn    # writes locale/bn/LC_MESSAGES/django.po and .mo
.\.venv\Scripts\python.exe manage.py check_bn    # lists interface text that has no Bangla yet
```

`build_bn` needs no GNU gettext tools. The tests fail if a string has no Bangla or if `build_bn` was not run after an edit.

## Layout

```
config/            settings (read from .env), urls
deploy/            gunicorn service, nginx site and backup timer for a Linux server (see docs/DEPLOY.md)
apps/core/         public pages, error pages, health / robots / sitemap, security headers, rate limits, deploy checks, backup command, third-party UI libraries (vendor.py), Bangla catalog tools
apps/accounts/     users, sign-up, login, verification codes, demo accounts
apps/companies/    company profiles, documents, verification workflow and review pages
apps/catalog/      industries and machine categories
apps/content/      editable site content and platform settings
apps/machines/     machine listings, photos, calendar and maintenance, search, marketplace and listing review
apps/rentals/      rentals: fixed-rental request, negotiation, versioned agreement (PDF), payment schedule, messages, partnership production report
apps/partnerships/ production partnership proposals: form with live share calculation, decisions, revision, My Requests list
apps/finance/      payments pages, receipt PDFs, agreements lists, provider earnings, machine depreciation and price suggestion
apps/analytics/    overview dashboards, Asset Utilization (with Adjust Terms), provider Analytics, platform statistics and the SDG 9 Impact page
apps/notifications/ in-app notifications (the count beside Dashboard), the Notifications pages and each person's notification preferences
apps/trust/        reviews and ratings, disputes and paid-rental cancellation requests, dispute evidence
apps/assistant/    the rule-based visitor assistant (a port of the prototype's bot; no AI service) and its question log
apps/panel/        the admin panel's add / edit / delete pages
apps/workspace/    /owner/, /sme/ and /admin/ workspaces and their menus
templates/         base.html, partials/ (header, menu, footer, banner…), core/ pages
static/css/        makron.css = the prototype's design system; site.css = additions for Django
static/js/         theme.js: applies the saved light / dark theme before the page draws; makron.js: theme switch, menu, scroll effects, home hero; ui.js: the themed dropdowns (Select2), tables (DataTables), calendars (FullCalendar) and date pickers (flatpickr) on every page, libraries from apps/core/vendor.py; workspace.js: confirm buttons, dialogs, auto-submitting pickers; charts.js: chart tooltips and table view; machine.js: filters, gallery; rental.js: live rental estimate and partnership share calculation; assistant.js: the chat assistant
static/img/equipment  bundled machine photos (Wikimedia Commons, credited on each page)
static/img, media  logos, icons, hero video and section photos from the prototype
locale/            bn.txt, bn_extra.txt and the built Bangla catalog
```
