# Put MAKRON on machineries.rental.thingbd.com

`install.sh` installs the app on **one subdomain** of a server that already hosts other sites, without touching those sites. The app is `site/index.html`, one static file, plus its link-preview image and icons (`og-image.jpg`, `favicon.ico`, `apple-touch-icon.png`).

## Run it (about 2 minutes)

1. From your computer, open a terminal on the server. On Windows, open **PowerShell**:
   ```
   ssh root@<server-ip>
   ```
   Then type the root password.

2. On the server, download the script and look first. `check` changes nothing:
   ```
   curl -fsSLo makron-install.sh https://raw.githubusercontent.com/Deep-RB/Equipment-Marketplace/main/deploy/install.sh
   bash makron-install.sh check
   ```
   It lists the sites it found, the control panel (if any) and exactly what it plans to do.

3. Install:
   ```
   bash makron-install.sh deploy
   ```
   It shows the plan again and asks `Proceed? [y/N]`. Type `y`.

4. Open http://machineries.rental.thingbd.com/. If the HTTPS step succeeded, use https:// instead.

If the script prints **STOPPED — nothing was changed**, the reason under it says what to do. The usual one is a control panel: create the subdomain in the panel as a static/HTML site, then run `deploy` again. If you are unsure, send the output to your developer.

## What it does

| Your server | What the script does |
|---|---|
| Plain **nginx** or **Apache**, subdomain not set up yet | Creates `/var/www/machineries.rental.thingbd.com/` with the app files, and one config file named after the subdomain. Runs the web server's config test, then a graceful reload (no downtime). Then gets a free Let's Encrypt certificate for this subdomain only and turns on HTTPS. |
| Subdomain **already exists** (made in a panel or by hand) | Backs up that site's folder, then puts the app files in it. It changes no config and reloads nothing. |
| Anything else | Stops without changing anything. Examples: a panel without the subdomain, Docker/Traefik, a folder shared with another site, a folder that already holds a site. |

Safety rules:

- It never edits, moves or reloads anything that belongs to another site.
- It checks the config before and after adding its file. If the test fails, it removes its file again and does not reload.
- It never restarts the web server. It never enables Apache modules.
- It downloads the files from GitHub and checks each one's SHA-256 before installing them.
- Before replacing anything it makes a backup in `/root/makron-backups/<date-time>/`.

HTTPS is requested only when the subdomain's DNS already points at the server. If DNS isn't ready yet, the site goes live on http:// first. Run `deploy` again once DNS works to add HTTPS. Renewal is automatic: certbot's timer renews the certificate, and a deploy hook reloads the web server.

## Later

| Task | Command |
|---|---|
| Update to the newest build on `main` | `MAKRON_REF=main bash makron-install.sh deploy` |
| See what is installed | `cat /var/www/machineries.rental.thingbd.com/.makron-deployed` |
| Remove MAKRON (other sites untouched) | `bash makron-install.sh uninstall` |
| Get certificate-expiry emails | Add `CERT_EMAIL=you@example.com` before `bash makron-install.sh deploy` |
| Different subdomain | Add `DOMAIN=other.example.com` before the command |

## How it was tested

These tests ran on a mock Ubuntu 24.04 server with three live sites and a default site. After every run, the three sites were compared byte for byte.

- **nginx:** new site, HTTPS, update and uninstall.
- **Apache:** new site, HTTPS with and without `mod_ssl`, and uninstall.
- **Existing panel-style subdomain:** the app went into its folder, kept the owner and changed no config.
- **Refusals:** the script stopped, changing nothing, when:
  - the subdomain pointed at a live site's folder;
  - the subdomain's folder held a WordPress install;
  - a control panel was present without the subdomain;
  - a config failed nginx's test (rolled back, no reload).
