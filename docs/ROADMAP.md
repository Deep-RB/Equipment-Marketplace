# MAKRON Django build — roadmap

Each phase is built on its own git branch, on top of the previous one, and reviewed before the next starts.
Reference for every phase: the prototype in `makron/` (open `site/index.html` and use its demo buttons) and the
old Flask schema (`git show main:makron/server/db.py`).

| # | Phase | Status | Branch |
|---|---|---|---|
| 0 | Setup & design system | **Done** | `phase-0-setup` |
| 1 | Accounts & roles | **Done** | `phase-1-accounts` |
| 2 | Company profile, admin verification & admin panel | **Done** | `phase-1-accounts` (uncommitted) |
| 3 | Equipment (provider) | Next | |
| 4 | Public marketplace | | |
| 5 | Fixed rental workflow | | |
| 6 | Production partnership workflow | | |
| 7 | Payments, agreements & earnings | | |
| 8 | Dashboards & analytics | | |
| 9 | Reviews, disputes, notifications, assistant | | |
| 10 | Bangla review & polish | | |
| 11 | Tests & go-live | | |

## Phase 0 — Setup & design system (done)

- Django 5.2 project: `config/` settings read from `.env` (SECRET_KEY required unless DEBUG; SQLite by default, PostgreSQL/MySQL via `DB_ENGINE`; `HTTPS_ONLY` for production cookies/redirects), time zone Asia/Dhaka.
- Design system: the prototype's `styles.css` copied unchanged as `static/css/makron.css`; Django-only additions in `static/css/site.css`. Light and dark themes (saved in the browser, set before first paint), logos for both themes.
- Layout: top bar (transparent over the home hero, solid on scroll), full-screen menu, page banners, footer, phone tab bar, flash messages, 404/500 pages.
- Public pages: Home (scrubbed hero video, typewriter, pills, sections), Industries, How it works, About, Contact.
- Placeholders that name their phase: Explore (Phase 4); Login and Register were placeholders until Phase 1.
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

## Decisions still open

- **SMS gateway** for phone verification (and later notifications): pick a Bangladesh provider, then add its backend in `apps/accounts/sms.py`. Until then phone numbers are collected but not verified in production.
- **Email sending** in production: SMTP account (`EMAIL_HOST`, …) needed before launch.
- **Login limits across processes:** the failed-login counter uses the default in-memory cache; production with several worker processes needs a shared cache (file, database or Redis) — Phase 11.

- **Font:** the prototype loads "Helvetica Now" from a free font site; its licence is unclear, so the Django app does not load it and uses Helvetica / Arial (Noto Sans Bengali / Nirmala UI for Bangla). Add a licensed web font later if wanted.
- **Machine photos:** some photos in the prototype's `credits.csv` are marked NOT VERIFIED; check before using them in Phase 3/4.
- **Bangla wording:** needs a native speaker's review (Phase 10).
- **Company documents backup:** `PRIVATE_MEDIA_ROOT` must be backed up with the database (Phase 11).
