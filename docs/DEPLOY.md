# Deploying MAKRON

This guide puts MAKRON on a Linux server (Ubuntu 24.04 LTS) with nginx in front, gunicorn running
Django, HTTPS from Let's Encrypt and a nightly backup. The files it uses are in [`deploy/`](../deploy).
At the end is the [go-live checklist](#go-live-checklist).

A small server is enough to start: 1 to 2 CPUs, 2 GB RAM, 20 GB disk.

## 1. Choose the database

| | SQLite (default) | PostgreSQL |
|---|---|---|
| Setup | nothing to install | `apt install postgresql`, one database and user |
| Good for | a launch and modest traffic: one server, a few thousand requests an hour | many people writing at once, several servers |
| Backup | `manage.py backup` copies the file safely while the site runs | `manage.py backup` (fixtures) plus `pg_dump` |

SQLite runs in WAL mode with a 20-second lock wait, so readers never block and short writes queue up.
Moving to PostgreSQL later is a `backup` → `migrate` → `loaddata` job (see [Restore](#restore-a-backup)).

## 2. Prepare the server

```bash
sudo apt update && sudo apt install -y python3.12 python3.12-venv nginx certbot python3-certbot-nginx git
sudo adduser --system --group --home /srv/makron makron
sudo usermod -aG www-data makron
sudo -u makron git clone https://github.com/Rabbi-2529/hire.git /srv/makron
cd /srv/makron
sudo -u makron python3.12 -m venv .venv
sudo -u makron .venv/bin/pip install -r requirements-production.txt
sudo -u makron mkdir -p data media private backups logs
sudo chmod 750 private backups data
```

## 3. Settings (`/srv/makron/.env`)

Copy `.env.example` to `.env` and set at least these (blank values mean the default):

```ini
DEBUG=0
SECRET_KEY=            # python3 -c "import secrets; print(secrets.token_urlsafe(50))"
ALLOWED_HOSTS=makron.example,www.makron.example
CSRF_TRUSTED_ORIGINS=https://makron.example,https://www.makron.example
HTTPS_ONLY=1
TRUSTED_PROXIES=1      # nginx is one proxy in front of Django

DB_ENGINE=sqlite3
DB_NAME=data/db.sqlite3
# or: DB_ENGINE=postgresql, DB_NAME=makron, DB_USER=makron, DB_PASSWORD=..., DB_HOST=127.0.0.1

CONTACT_EMAIL=support@makron.example
EMAIL_HOST=smtp.example.com
EMAIL_PORT=587
EMAIL_HOST_USER=...
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=MAKRON <support@makron.example>
ADMINS=Your Name <you@makron.example>

DEMO_MODE=0
SMS_BACKEND=           # empty: phone verification stays off until an SMS gateway is chosen
LOG_FILE=logs/makron.log
```

`chmod 600 .env`: it holds the secret key and the email password.

- **Cache**: with `DEBUG=0` the default is a table in the database (`CACHE_BACKEND=db`), shared by
  all gunicorn workers, so login and rate limits count correctly. `redis` works too
  (`CACHE_LOCATION=redis://127.0.0.1:6379/1`, add `redis` to the requirements).
- **HSTS**: `HTTPS_ONLY=1` tells browsers to use HTTPS only for 30 days (`HSTS_SECONDS`). Once the site
  has run on HTTPS for a while, raise it to a year (31536000). `HSTS_INCLUDE_SUBDOMAINS` and
  `HSTS_PRELOAD` stay off unless every subdomain is on HTTPS too: they are hard to undo.
  `check --deploy` lists these two as warnings (security.W005, W021); that is expected.
- **Content Security Policy**: scripts load only from this site and cdnjs.cloudflare.com (Select2,
  DataTables, FullCalendar, flatpickr, pinned with SRI). `CSP_REPORT_ONLY=1` makes the browser only
  report violations, for a first look if you add something new.

## 4. Build the site

```bash
cd /srv/makron
sudo -u makron .venv/bin/python manage.py migrate          # also creates industries, categories, site text
sudo -u makron .venv/bin/python manage.py createcachetable
sudo -u makron .venv/bin/python manage.py collectstatic --noinput
sudo -u makron .venv/bin/python manage.py createsuperuser  # the first administrator (email + name)
sudo -u makron .venv/bin/python manage.py check --deploy
```

`check --deploy` must show no `makron.*` warnings and no errors. Do **not** run `seed_demo` on a real
site. The Bangla catalog (`locale/bn/LC_MESSAGES/django.mo`) is in the repository, so there is nothing
to build.

## 5. gunicorn and nginx

```bash
sudo cp deploy/makron.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now makron
sudo systemctl status makron          # "active (running)"

sudo cp deploy/nginx.conf /etc/nginx/sites-available/makron
sudo sed -i 's/makron.example/YOUR-DOMAIN/g' /etc/nginx/sites-available/makron
sudo ln -s /etc/nginx/sites-available/makron /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx

sudo certbot --nginx -d YOUR-DOMAIN -d www.YOUR-DOMAIN --redirect
```

Point the domain's DNS (A / AAAA records) at the server before running certbot.
Three workers suit 1 to 2 CPUs; the usual rule is 2 × CPUs + 1.

Hosts without nginx (a PaaS or a panel host): run `gunicorn config.wsgi` the way the host says, set
`SERVE_MEDIA=1` so Django serves uploaded photos itself, and keep `TRUSTED_PROXIES` equal to the number
of proxies the host puts in front (usually 1).

## 6. Backups

```bash
sudo cp deploy/makron-backup.service deploy/makron-backup.timer /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now makron-backup.timer
sudo systemctl start makron-backup    # one now, to check
ls -lh /srv/makron/backups
```

Every night `manage.py backup` writes `backups/makron-YYYYMMDD-HHMMSS.zip` with the database, the
company documents (`private/`) and the uploaded photos (`media/`), and keeps the newest 14
(`BACKUP_KEEP`). It also clears expired sessions. **Copy the backups off the server** (rsync, rclone to
cloud storage): a backup on the same disk does not survive the disk.

### Restore a backup

Try this once before launch, on a copy of the server or your own machine.

```bash
sudo systemctl stop makron
cd /srv/makron && mkdir -p /tmp/restore && unzip backups/makron-20270101-023000.zip -d /tmp/restore
cat /tmp/restore/backup.json            # when it was made, which database, the migrations
# SQLite:
sudo -u makron cp /tmp/restore/db.sqlite3 data/db.sqlite3
sudo -u makron rm -f data/db.sqlite3-wal data/db.sqlite3-shm
# PostgreSQL (an empty database): migrate, then load the rows
#   sudo -u makron .venv/bin/python manage.py migrate
#   sudo -u makron .venv/bin/python manage.py loaddata /tmp/restore/data.json
sudo -u makron rsync -a /tmp/restore/private/ private/
sudo -u makron rsync -a /tmp/restore/media/ media/
sudo -u makron .venv/bin/python manage.py migrate   # if the code is newer than the backup
sudo systemctl start makron && rm -rf /tmp/restore
```

## 7. Monitoring and logs

- **Health check**: `https://YOUR-DOMAIN/health/` answers `{"status": "ok", "database": "ok", "cache": "ok"}`
  with 200, or 503 when the database or cache fails. Point an uptime monitor (UptimeRobot, Better
  Stack and similar) at it.
- **Errors**: a server error emails everyone in `ADMINS` with the details, and is written to the log.
- **Logs**: `journalctl -u makron -f` (gunicorn and Django), `logs/makron.log` (if `LOG_FILE` is set,
  rotated at 5 MB × 5), `/var/log/nginx/makron.*.log`.

## 8. Updating the site

```bash
cd /srv/makron
sudo systemctl start makron-backup             # a fresh backup first
sudo -u makron git pull
sudo -u makron .venv/bin/pip install -r requirements-production.txt
sudo -u makron .venv/bin/python manage.py migrate
sudo -u makron .venv/bin/python manage.py collectstatic --noinput
sudo -u makron .venv/bin/python manage.py check --deploy
sudo systemctl reload makron                   # workers restart one by one, no downtime
```

To roll back: `git checkout <previous commit>`, then the same steps. If a migration changed data,
restore the backup made just before.

## What is already protected

- HTTPS only, secure and HttpOnly cookies, HSTS, clickjacking blocked (`X-Frame-Options: DENY`,
  `frame-ancestors 'none'`), a Content Security Policy with no inline scripts, a Permissions Policy.
- Login: 5 wrong passwords lock the account for 15 minutes, 30 from one network lock that network.
  Sign-ups (10 an hour per network), password-reset emails (10 an hour per network, 3 per address) and
  the chat assistant (30 messages a minute) are limited too. Behind nginx the visitor's real address
  is used (`TRUSTED_PROXIES`).
- Company documents and dispute evidence are outside the web folders and are sent only after a
  permission check, with `Content-Security-Policy: sandbox`. `check --deploy` stops (makron.E001) if
  `PRIVATE_MEDIA_ROOT` is ever put inside `MEDIA_ROOT` or `STATIC_ROOT`.
- Friendly error pages (400, 403, 404, 500, and an expired form page) in English and Bangla.
- `robots.txt` keeps search engines out of workspaces and account pages; `sitemap.xml` lists the public
  pages and every listed machine.

## Go-live checklist

Settings and data

- [ ] `DEBUG=0`, a new `SECRET_KEY` (never the development one), `.env` is `chmod 600`
- [ ] `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` name the real domain
- [ ] `HTTPS_ONLY=1`, `TRUSTED_PROXIES=1` (nginx)
- [ ] `DEMO_MODE=0`; `seed_demo` never run; no `@makron.demo` accounts in Admin → Users
- [ ] `CONTACT_EMAIL`, `DEFAULT_FROM_EMAIL` and the SMTP settings are real; a password-reset email arrives
- [ ] `SMS_BACKEND` empty (phone verification off) until an SMS gateway is chosen
- [ ] `ADMINS` set, so failures are emailed
- [ ] `migrate`, `createcachetable`, `collectstatic` done; `check --deploy` shows only security.W005 / W021
- [ ] The first administrator made with `createsuperuser`; their own password, not shared

Server

- [ ] The certificate works (`https://` with no warning); `http://` redirects to `https://`
- [ ] `systemctl status makron` and `makron-backup.timer` are active
- [ ] One backup made, copied off the server, and **restored once** on another machine
- [ ] `/health/` monitored; the firewall allows only 22, 80, 443 (`ufw allow OpenSSH 'Nginx Full'`)
- [ ] OS security updates on (`unattended-upgrades`)

On the live site

- [ ] Register a provider and a renter, verify by email, sign in and out, reset a password
- [ ] List a machine with photos; approve it as administrator; it appears on Explore and in `/sitemap.xml`
- [ ] Request a rental, accept it, open the agreement PDF and the receipt
- [ ] Upload a company document; it opens for the company and administrators only
- [ ] Switch to বাংলা and to the dark theme on a phone
- [ ] The browser console shows no Content Security Policy errors
