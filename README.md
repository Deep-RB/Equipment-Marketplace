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

Administrators manage everything from MAKRON's own panel at `/admin/` (not Django's default admin):

| Menu | What it does |
|---|---|
| Provider / Renter Verification | Queues of companies waiting for a decision; open one to check documents, tick the checklist, approve, ask for information or reject. The company gets an email about each decision. |
| All companies | Every company with status filters. "Edit company details" changes a company on its behalf; administrators can also upload or remove its documents. |
| Users | Add accounts (the person gets an emailed link to choose a password; administrators never see passwords), edit name, email, phone, role and verification, suspend, restore or delete. You cannot change your own role, suspend yourself, or remove the last active administrator. |
| Industries & categories | The industries companies choose from and their machine categories, with icons, order and Bangla names. An industry in use cannot be deleted, only hidden. |
| Site content | Home page buttons, sections, "How it works" steps, "Why MAKRON" reasons, FAQ and page banners, each in English and Bangla (Bangla pages fall back to English when empty). |
| Machine Listings | Every machine listing with a status filter. Open one to approve it, reject it with a note, or withdraw an approval; the provider gets an email. |
| Platform settings | Support email and phone, office address and hours, home page sentence, footer text, social links, and whether new machine listings need approval. |

Django's built-in admin is off. A developer can turn it on at `/django-admin/` with `DJANGO_ADMIN=1` in `.env`.

**Machine photos** uploaded by providers are public files under `MEDIA_ROOT` (default `media/`, never committed); bundled photos are in `static/img/equipment/` with their Wikimedia Commons credits in `apps/machines/photos.py`.

**Company documents** are stored in `PRIVATE_MEDIA_ROOT` (default `private/`, never committed), never under `/media/`. They are served through a permission check to the company and administrators only. Back this folder up with the database.

## Tests

```powershell
.\.venv\Scripts\python.exe manage.py test apps
```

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
apps/core/         public pages, site-wide context, Bangla catalog tools, tests
apps/accounts/     users, sign-up, login, verification codes, demo accounts
apps/companies/    company profiles, documents, verification workflow and review pages
apps/catalog/      industries and machine categories
apps/content/      editable site content and platform settings
apps/machines/     machine listings, photos, calendar and maintenance, search, marketplace and listing review
apps/panel/        the admin panel's add / edit / delete pages
apps/workspace/    /owner/, /sme/ and /admin/ workspaces and their menus
templates/         base.html, partials/ (header, menu, footer, banner…), core/ pages
static/css/        makron.css = the prototype's design system; site.css = additions for Django
static/js/         makron.js: theme switch, menu, scroll effects, home hero; workspace.js: tables, searchable selects; machine.js: filters, gallery, calendar
static/img/equipment  bundled machine photos (Wikimedia Commons, credited on each page)
static/img, media  logos, icons, hero video and section photos from the prototype
locale/            bn.txt, bn_extra.txt and the built Bangla catalog
```
