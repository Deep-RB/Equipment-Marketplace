# MAKRON Django build — roadmap

Each phase is built on its own git branch, on top of the previous one, and reviewed before the next starts.
Reference for every phase: the prototype in `makron/` (open `site/index.html` and use its demo buttons) and the
old Flask schema (`git show main:makron/server/db.py`).

| # | Phase | Status | Branch |
|---|---|---|---|
| 0 | Setup & design system | **Done** | `phase-0-setup` |
| 1 | Accounts & roles | Next | |
| 2 | Company profile & admin verification | | |
| 3 | Equipment (provider) | | |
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
- Placeholders that name their phase: Explore (Phase 4), Login and Register (Phase 1).
- English/Bangla: language switch in the top bar (cookie `makron_lang`); `manage.py build_bn` turns `locale/bn.txt` + `bn_extra.txt` into Django's catalog; `manage.py check_bn` lists untranslated text; `num` template filter shows Bangla digits.
- Tests: 13 (pages, language switch, Bangla catalog complete and up to date).

## Decisions still open

- **Font:** the prototype loads "Helvetica Now" from a free font site; its licence is unclear, so the Django app does not load it and uses Helvetica / Arial (Noto Sans Bengali / Nirmala UI for Bangla). Add a licensed web font later if wanted.
- **Machine photos:** some photos in the prototype's `credits.csv` are marked NOT VERIFIED; check before using them in Phase 3/4.
- **Bangla wording:** needs a native speaker's review (Phase 10).
- **Industries/categories** are fixed in `apps/core/constants.py` until Phase 3 moves them into the database.
