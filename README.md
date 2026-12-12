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
templates/         base.html, partials/ (header, menu, footer, banner…), core/ pages
static/css/        makron.css = the prototype's design system; site.css = additions for Django
static/js/         makron.js: theme switch, menu, scroll effects, home hero
static/img, media  logos, icons, hero video and section photos from the prototype
locale/            bn.txt, bn_extra.txt and the built Bangla catalog
```
