#!/usr/bin/env bash
# MAKRON — install the frontend prototype on one subdomain of an existing server.
#
#   bash install.sh check       look only, change nothing (default)
#   bash install.sh deploy      install or update (asks before changing anything)
#   bash install.sh uninstall   remove only what this script added
#
# Safety rules this script keeps:
#   * It never edits, moves or reloads anything for another site.
#   * It writes only its own new files (one web-server config named after the
#     domain, one web folder), or only the app files in the subdomain's own
#     folder when the subdomain already exists (after a backup).
#   * Before and after adding a config it runs the web server's own config test;
#     if the test fails it removes its file again and does not reload.
#   * It reloads (graceful, no downtime), never restarts.
#   * Anything it does not recognise (control panel without a site for the
#     domain, Docker/Traefik/Caddy, a folder shared with another site, a folder
#     with real content in it) makes it stop without changing anything.
#
# Optional environment variables:
#   DOMAIN        default machineries.rental.thingbd.com
#   MAKRON_REF    git commit/branch to take the site/ files from (default: pinned, checksum-verified)
#   CERT_EMAIL    email for Let's Encrypt expiry notices (default: none)
#   NO_HTTPS=1    skip the certificate step
#   ASSUME_YES=1  do not ask for confirmation
set -euo pipefail

DOMAIN="${DOMAIN:-machineries.rental.thingbd.com}"
REPO="Deep-RB/Equipment-Marketplace"
PINNED_REF="6899a9944e5847b660a6cde65b4d22f9741f4122"
# The app (index.html, required) and the files its link-preview and icon tags point to.
# index.html goes last, so the page goes live after the files it refers to.
FILES=(og-image.jpg favicon.ico apple-touch-icon.png index.html)
declare -A PINNED_SHA256=(
  [index.html]=f65bd4dfdd88d450d719c6ce9f34cfa9d780e4de7da5f4e6ddd553b49dc7cc94
  [og-image.jpg]=ec742b8a4f9c9960bf79f59c857b9d0d346e6f6f08901d2069c9ba522c2669cb
  [favicon.ico]=f814f40d43eacbec641bfa3b3f017dfdf714e0649dca8b07b21f301d57190cde
  [apple-touch-icon.png]=40bcd4935a3ea01f433375de4d4a1498f25bad435f2aae0dd3116f56728aef05
)
REF="${MAKRON_REF:-$PINNED_REF}"
BASE_URL="https://raw.githubusercontent.com/${REPO}/${REF}/site"
MARKER="Managed by MAKRON deploy/install.sh"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP_DIR="/root/makron-backups/${STAMP}"
NEW_ROOT="/var/www/${DOMAIN}"
ACTION="${1:-check}"

say()  { printf '%s\n' "$*"; }
ok()   { printf '  [ok]   %s\n' "$*"; }
info() { printf '  [..]   %s\n' "$*"; }
warn() { printf '  [!!]   %s\n' "$*"; }
stop() { printf '\nSTOPPED — nothing was changed.\nReason: %s\n' "$*"; exit 2; }
have() { command -v "$1" >/dev/null 2>&1; }

[ "$(id -u)" -eq 0 ] || { say "Run as root."; exit 1; }
case "$ACTION" in check|deploy|uninstall) ;; *) say "Usage: bash install.sh [check|deploy|uninstall]"; exit 1;; esac

# ---------------------------------------------------------------- inspection
CONF_DIRS=()
for d in /etc/nginx /etc/apache2 /etc/httpd /usr/local/lsws/conf /www/server/panel/vhost \
         /etc/caddy /usr/local/apache/conf /usr/local/etc/nginx; do
  [ -d "$d" ] && CONF_DIRS+=("$d")
done

detect_panel() {
  local p=""
  [ -d /usr/local/cpanel ] && p="$p cPanel"
  [ -d /usr/local/psa ] && p="$p Plesk"
  [ -d /usr/local/CyberCP ] && p="$p CyberPanel"
  [ -d /usr/local/lsws ] && [ ! -d /usr/local/CyberCP ] && p="$p OpenLiteSpeed"
  [ -d /www/server/panel ] && p="$p aaPanel"
  [ -d /usr/local/hestia ] && p="$p HestiaCP"
  [ -d /usr/local/vesta ] && p="$p VestaCP"
  { [ -d /home/clp ] || have clpctl; } && p="$p CloudPanel"
  [ -d /usr/local/webuzo ] && p="$p Webuzo"
  [ -d /usr/local/directadmin ] && p="$p DirectAdmin"
  [ -d /usr/local/ispconfig ] && p="$p ISPConfig"
  [ -d /etc/webmin/virtual-server ] && p="$p Virtualmin"
  [ -d /RunCloud ] && p="$p RunCloud"
  [ -d /data/coolify ] && p="$p Coolify"
  [ -d /etc/dokploy ] && p="$p Dokploy"
  if have docker && timeout 5 docker ps --format '{{.Names}}' 2>/dev/null | grep -qiE 'easypanel|traefik|caddy|nginx-proxy'; then
    p="$p Docker-proxy"
  fi
  printf '%s' "${p# }"
}

port_owner() { # which program listens on TCP port $1
  if have ss; then
    { ss -ltnpH 2>/dev/null | awk -v p=":$1" '$4 ~ p"$" {print $6}' | grep -o '"[^"]*"' | tr -d '"' | sort -u | tr '\n' ' '; } || true
  elif have netstat; then
    { netstat -ltnp 2>/dev/null | awk -v p=":$1" '$4 ~ p"$" {print $7}' | cut -d/ -f2 | sort -u | tr '\n' ' '; } || true
  fi
}

# nginx: print "names<TAB>root" for every server{} block of a file
nginx_blocks() {
  # Split the file into statements first ("{", "}" and ";" end a statement),
  # so one-line blocks like  server { listen 80; server_name a; root /x; }  parse too.
  awk '
  function stmt(s,   n,a,i) {
    sub(/^[ \t]+/,"",s); sub(/[ \t]+$/,"",s)
    if (s=="") return
    if (s=="}") { depth--; if (ins && depth<=sd) { gsub(/["'"'"']/,"",root); print names "\t" root; ins=0 }; return }
    if (s ~ /\{$/) {
      if (!ins && s ~ /^server[ \t]*\{$/) { ins=1; sd=depth; names=""; root="" }
      depth++; return
    }
    if (ins && depth==sd+1) {
      n=split(s,a,/[ \t;]+/)
      if (a[1]=="server_name") for(i=2;i<=n;i++) if(a[i]!="") names=names" "a[i]
      if (a[1]=="root") root=a[2]
    }
  }
  { line=$0; sub(/#.*/,"",line)
    gsub(/\{/,"{\n",line); gsub(/\}/,"\n}\n",line); gsub(/;/,";\n",line)
    n=split(line,parts,"\n"); for(j=1;j<=n;j++) stmt(parts[j]) }
  ' "$1" 2>/dev/null
}

# apache: print "names<TAB>root" for every <VirtualHost> block of a file
apache_blocks() {
  awk '
  { line=$0; sub(/^[ \t]*#.*/,"",line); l=tolower(line) }
  l ~ /^[ \t]*<virtualhost[ \t>]/   { ins=1; names=""; root=""; next }
  ins && l ~ /^[ \t]*<\/virtualhost>/ { gsub(/["'"'"']/,"",root); print names "\t" root; ins=0; next }
  ins && l ~ /^[ \t]*(servername|serveralias)[ \t]/ { n=split(line,a,/[ \t]+/); for(i=1;i<=n;i++){t=tolower(a[i]); sub(/:[0-9]+$/,"",t); if(t!="" && t!="servername" && t!="serveralias") names=names" "t} }
  ins && l ~ /^[ \t]*documentroot[ \t]/ { n=split(line,b,/[ \t]+/); for(i=1;i<=n;i++) if(tolower(b[i])=="documentroot"){root=b[i+1]; break} }
  ' "$1" 2>/dev/null
}

all_blocks() { # "kind<TAB>file<TAB>names<TAB>root" for every config file we can read
  local f
  [ "${#CONF_DIRS[@]}" -gt 0 ] || return 0
  while IFS= read -r f; do
    case "$f" in
      */nginx/*) nginx_blocks "$f" | sed "s|^|nginx\t$f\t|" ;;
      */apache2/*|*/httpd/*|*/apache/*) apache_blocks "$f" | sed "s|^|apache\t$f\t|" ;;
    esac
  done < <(find -L "${CONF_DIRS[@]}" -type f \( -name '*.conf' -o -path '*sites-enabled*' -o -path '*sites-available*' -o -name 'nginx.conf' \) 2>/dev/null | sort -u)
}

names_have_domain() { case " $1 " in *" $DOMAIN "*) return 0;; *) return 1;; esac; }

server_ips() { hostname -I 2>/dev/null | tr ' ' '\n' | grep -v '^$' || true; }
dns_ips()    { getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1}' | sort -u || true; }

PANEL="$(detect_panel)"
P80="$(port_owner 80)"; P443="$(port_owner 443)"
NGINX_BIN=""; have nginx && NGINX_BIN="$(command -v nginx)"
APACHE_CTL=""; for c in apache2ctl apachectl httpd; do have "$c" && { APACHE_CTL="$(command -v "$c")"; break; }; done

BLOCKS="$(all_blocks || true)"
OUR_CONF=""      # a config file written by this script
MATCHES=""       # blocks naming our domain
if [ "${#CONF_DIRS[@]}" -gt 0 ]; then
  OUR_CONF="$(grep -rlsF -- "$MARKER" "${CONF_DIRS[@]}" 2>/dev/null | grep -v -- '-enabled/' | head -1 || true)"
fi
while IFS=$'\t' read -r kind file names root; do
  [ -n "${kind:-}" ] || continue
  names_have_domain "$names" && MATCHES+="${kind}"$'\t'"${file}"$'\t'"${root}"$'\n'
done <<< "$BLOCKS"
MATCH_ROOTS="$(printf '%s' "$MATCHES" | awk -F'\t' 'NF>=3 && $3!="" {print $3}' | sort -u)"
OTHER_MENTIONS=""
if [ "${#CONF_DIRS[@]}" -gt 0 ]; then
  OTHER_MENTIONS="$(grep -rlsF -- "$DOMAIN" "${CONF_DIRS[@]}" 2>/dev/null | grep -v -- '-enabled/' | sort -u || true)"
fi

say "MAKRON install — ${ACTION} — domain: ${DOMAIN}"
say "Server"
info "OS: $(. /etc/os-release 2>/dev/null; echo "${PRETTY_NAME:-unknown}")"
info "IPs on this machine: $(server_ips | tr '\n' ' ')"
info "Port 80 served by: ${P80:-nothing}   Port 443 served by: ${P443:-nothing}"
info "nginx: ${NGINX_BIN:-not installed}   apache: ${APACHE_CTL:-not installed}"
info "Control panel: ${PANEL:-none detected}"
SITES="$(printf '%s\n' "$BLOCKS" | awk -F'\t' 'NF>=3 && ($3!="" || $4!="") {n=$3; sub(/^ /,"",n); if(n=="") n="(no name)"; printf "         - %-7s %s  ->  %s\n", $1, n, ($4==""?"(no folder: proxy/redirect)":$4)}' | sort -u || true)"
info "Sites configured on this server: $(printf '%s' "$SITES" | grep -c . || true)"
[ -n "$SITES" ] && printf '%s\n' "$SITES" | head -40
DNS="$(dns_ips | tr '\n' ' ')"
info "DNS for ${DOMAIN}: ${DNS:-does not resolve yet}"
DNS_OK=0
for ip in $(dns_ips); do server_ips | grep -qx "$ip" && DNS_OK=1; done
[ "${SKIP_DNS_CHECK:-0}" = 1 ] && DNS_OK=1
[ "$DNS_OK" = 1 ] && ok "DNS points at this server" || warn "DNS does not (yet) point at this server's IPs — HTTPS will be skipped"

# ---------------------------------------------------------------- plan
MODE=""; WEBROOT=""; KIND=""
if [ -n "$OUR_CONF" ]; then
  MODE="update-own"; WEBROOT="$NEW_ROOT"
  case "$OUR_CONF" in */nginx/*) KIND=nginx;; *) KIND=apache;; esac
elif [ -n "$MATCH_ROOTS" ]; then
  [ "$(printf '%s\n' "$MATCH_ROOTS" | wc -l)" -eq 1 ] || stop "several different folders are configured for ${DOMAIN}: $(echo $MATCH_ROOTS)"
  WEBROOT="$MATCH_ROOTS"; MODE="existing-site"
  case "$WEBROOT" in *'$'*|''|/) stop "the folder for ${DOMAIN} is written as '${WEBROOT}', which this script cannot resolve safely";; esac
  # never write into a folder another site also serves
  while IFS=$'\t' read -r kind file names root; do
    [ -n "${kind:-}" ] || continue
    names_have_domain "$names" && continue
    [ "${root%/}" = "${WEBROOT%/}" ] && stop "folder ${WEBROOT} is also served by another site (${file}: ${names:-default server})"
  done <<< "$BLOCKS"
  [ -d "$WEBROOT" ] || stop "${DOMAIN} is configured to serve ${WEBROOT}, but that folder does not exist"
  if [ ! -e "$WEBROOT/.makron-deployed" ]; then
    EXTRA="$(cd "$WEBROOT" && ls -A1 | grep -vxE 'index\.html|index\.htm|index\.php|\.htaccess|\.user\.ini|\.well-known|favicon\.ico|robots\.txt|404\.html|50x\.html|cgi-bin' || true)"
    [ -z "$EXTRA" ] || stop "${WEBROOT} already has content ($(echo $EXTRA | cut -c1-120)); refusing to put MAKRON on top of it"
  fi
elif [ -n "$OTHER_MENTIONS" ]; then
  stop "${DOMAIN} is mentioned in $(echo $OTHER_MENTIONS) but no folder could be read from it (proxy or panel-managed site?). Send this output to your developer."
elif [ -n "$PANEL" ]; then
  stop "control panel detected (${PANEL}). Create ${DOMAIN} in the panel as a static/HTML site first (the panel would overwrite hand-made configs), then run this script again — it will then only place the app files into that site's folder."
elif printf '%s' "$P80" | grep -qw nginx && [ -n "$NGINX_BIN" ]; then
  MODE="new-site"; KIND=nginx; WEBROOT="$NEW_ROOT"
elif printf '%s' "$P80" | grep -qwE 'apache2|httpd' && [ -n "$APACHE_CTL" ]; then
  MODE="new-site"; KIND=apache; WEBROOT="$NEW_ROOT"
else
  stop "port 80 is served by '${P80:-nothing}', which this script does not manage (supported: nginx, apache, or a panel site that already exists)."
fi

if [ "$MODE" = "new-site" ]; then
  if [ -e "$WEBROOT" ] && [ -n "$(ls -A "$WEBROOT" 2>/dev/null)" ]; then
    stop "${WEBROOT} already exists and is not empty"
  fi
fi

# nginx / apache file locations for a new site
NG_AVAIL=""; NG_LINK=""
if [ "$KIND" = nginx ]; then
  if [ -n "$OUR_CONF" ]; then NG_AVAIL="$OUR_CONF"
  elif [ -d /etc/nginx/sites-available ] && [ -d /etc/nginx/sites-enabled ] && grep -rqsE 'include[^;]*sites-enabled' /etc/nginx/nginx.conf; then
    NG_AVAIL="/etc/nginx/sites-available/${DOMAIN}.conf"; NG_LINK="/etc/nginx/sites-enabled/${DOMAIN}.conf"
  elif [ -d /etc/nginx/conf.d ] && grep -rqsE 'include[^;]*conf\.d' /etc/nginx/nginx.conf; then
    NG_AVAIL="/etc/nginx/conf.d/${DOMAIN}.conf"
  elif [ "$MODE" = new-site ]; then stop "cannot tell where nginx reads site configs from"; fi
  if [ -n "$NG_AVAIL" ] && [ -z "$NG_LINK" ] && [ -d /etc/nginx/sites-enabled ] && [ "${NG_AVAIL#/etc/nginx/sites-available/}" != "$NG_AVAIL" ]; then
    NG_LINK="/etc/nginx/sites-enabled/$(basename "$NG_AVAIL")"
  fi
fi
AP_CONF=""; AP_DEBIAN=0
if [ "$KIND" = apache ]; then
  if [ -n "$OUR_CONF" ]; then AP_CONF="$OUR_CONF"; [ -d /etc/apache2/sites-available ] && AP_DEBIAN=1
  elif [ -d /etc/apache2/sites-available ]; then AP_CONF="/etc/apache2/sites-available/${DOMAIN}.conf"; AP_DEBIAN=1
  elif [ -d /etc/httpd/conf.d ]; then AP_CONF="/etc/httpd/conf.d/${DOMAIN}.conf"
  elif [ "$MODE" = new-site ]; then stop "cannot tell where apache reads site configs from"; fi
fi

[ "$ACTION" != uninstall ] && say "Plan"
[ "$ACTION" != uninstall ] && case "$MODE" in
  update-own)    info "MAKRON is already installed by this script → replace the app files in ${WEBROOT} (backup first)." ;;
  existing-site) info "${DOMAIN} already exists (${MATCHES%%$'\t'*}) → back up ${WEBROOT} and place the app files there. No config change, no reload." ;;
  new-site)      info "Create ${WEBROOT} with the app files (${FILES[*]})"
                 [ "$KIND" = nginx ] && info "Add nginx config ${NG_AVAIL}${NG_LINK:+ (+ link ${NG_LINK})}, test it, graceful reload"
                 [ "$KIND" = apache ] && info "Add apache config ${AP_CONF}, test it, graceful reload"
                 if [ "${NO_HTTPS:-0}" != 1 ] && [ "$DNS_OK" = 1 ]; then info "Then get a Let's Encrypt certificate for ${DOMAIN} only and enable HTTPS"; fi ;;
esac
[ "$ACTION" != uninstall ] && info "Other sites: untouched."

# ---------------------------------------------------------------- uninstall
reload_server() {
  if [ "$1" = nginx ]; then
    if have systemctl && systemctl is-active --quiet nginx 2>/dev/null; then systemctl reload nginx; else "$NGINX_BIN" -s reload; fi
  else
    local svc=apache2; [ -d /etc/httpd ] && svc=httpd
    if have systemctl && systemctl is-active --quiet "$svc" 2>/dev/null; then systemctl reload "$svc"; else "$APACHE_CTL" -k graceful; fi
  fi
}
test_server() { if [ "$1" = nginx ]; then "$NGINX_BIN" -t 2>&1; else "$APACHE_CTL" -t 2>&1; fi; }

if [ "$ACTION" = uninstall ]; then
  [ -n "$OUR_CONF" ] || stop "no config written by this script was found"
  mkdir -p "$BACKUP_DIR"; cp -a "$OUR_CONF" "$BACKUP_DIR/"
  [ -n "$NG_LINK" ] && [ -L "$NG_LINK" ] && rm -f "$NG_LINK"
  [ "$KIND" = apache ] && [ "$AP_DEBIAN" = 1 ] && have a2dissite && a2dissite -q "$(basename "$OUR_CONF" .conf)" >/dev/null || true
  rm -f "$OUR_CONF"
  if test_server "$KIND" >/dev/null; then reload_server "$KIND"; ok "config removed and ${KIND} reloaded"; else cp -a "$BACKUP_DIR/$(basename "$OUR_CONF")" "$OUR_CONF"; stop "config test failed after removal — restored it"; fi
  [ -d "$NEW_ROOT" ] && [ -e "$NEW_ROOT/.makron-deployed" ] && tar -czf "$BACKUP_DIR/webroot.tar.gz" -C "$NEW_ROOT" . && rm -rf "$NEW_ROOT" && ok "removed ${NEW_ROOT} (backup in ${BACKUP_DIR})"
  say "Done. The certificate (if any) is kept; remove with: certbot delete --cert-name ${DOMAIN}"
  exit 0
fi

[ "$ACTION" = deploy ] || { say ""; say "Check only — nothing was changed. To install run:  bash $0 deploy"; exit 0; }

# ---------------------------------------------------------------- deploy
if [ "${ASSUME_YES:-0}" != 1 ]; then
  printf '\nProceed? [y/N] '
  read -r ans </dev/tty || ans=""
  case "$ans" in y|Y|yes|YES) ;; *) say "Cancelled — nothing was changed."; exit 0;; esac
fi

if [ "$MODE" = new-site ]; then
  PRE="$(test_server "$KIND")" || stop "the ${KIND} config test already fails before any change, so reloading would be unsafe:
$PRE"
fi

say "Downloading the app"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
have curl || have wget || stop "neither curl nor wget is installed"
fetch() { if have curl; then curl -fsSL --retry 3 -o "$2" "$1"; else wget -q -O "$2" "$1"; fi; }
GOT=()
for f in "${FILES[@]}"; do
  if fetch "${BASE_URL}/${f}" "$TMP/$f"; then GOT+=("$f")
  elif [ "$f" = index.html ]; then stop "could not download index.html from ${BASE_URL}"
  else rm -f "$TMP/$f"; warn "${f} is not in ${REF}; skipped (link previews or icons may be missing)"; fi
done
grep -q '<title>MAKRON' "$TMP/index.html" || stop "downloaded index.html does not look like the MAKRON app"
if [ "$REF" = "$PINNED_REF" ]; then
  for f in "${GOT[@]}"; do
    echo "${PINNED_SHA256[$f]}  $TMP/$f" | sha256sum -c --quiet - || stop "checksum mismatch on ${f}"
  done
  ok "${GOT[*]} downloaded and checksum verified (index.html $(stat -c %s "$TMP/index.html") bytes)"
else
  ok "${GOT[*]} downloaded from ${REF} (index.html $(stat -c %s "$TMP/index.html") bytes)"
fi

place_files() { # $1 = folder; each file is swapped in atomically
  local owner f; owner="$(stat -c '%u:%g' "$1")"
  [ "$MODE" = new-site ] && owner="root:root"
  for f in "${GOT[@]}"; do
    install -m 0644 "$TMP/$f" "$1/$f.makron-new"
    chown "$owner" "$1/$f.makron-new"
    mv -f "$1/$f.makron-new" "$1/$f"
  done
  printf 'MAKRON frontend prototype, deployed %s from %s@%s\n' "$STAMP" "$REPO" "$REF" > "$1/.makron-deployed"
  chown "$owner" "$1/.makron-deployed"; chmod 0644 "$1/.makron-deployed"
}

if [ "$MODE" != new-site ]; then
  mkdir -p "$BACKUP_DIR"
  tar -czf "$BACKUP_DIR/webroot-before.tar.gz" -C "$WEBROOT" . && ok "backup of ${WEBROOT} → ${BACKUP_DIR}/webroot-before.tar.gz"
  for f in index.php index.htm; do
    [ -e "$WEBROOT/$f" ] && mv "$WEBROOT/$f" "$BACKUP_DIR/$f" && info "moved placeholder ${f} to the backup (it would hide index.html)"
  done
  place_files "$WEBROOT"; ok "app files placed in ${WEBROOT}"
fi

nginx_conf() { # $1 = with-ssl(0/1)
  # add IPv6 listeners only if nginx already listens on IPv6 port 80 right now
  local v6=0
  if have ss; then ss -ltnH 2>/dev/null | awk '{print $4}' | grep -qE '^\[::\]:80$|^\*:80$' && v6=1
  else grep -rhsE '^[^#]*listen[ \t]+\[::\]' /etc/nginx/sites-enabled /etc/nginx/conf.d /etc/nginx/nginx.conf >/dev/null 2>&1 && v6=1; fi
  cat <<EOF
# ${MARKER} — ${DOMAIN}
# Static single-file app. Remove with: bash install.sh uninstall
EOF
  if [ "$1" = 1 ]; then cat <<EOF
server {
    listen 80;
$( [ $v6 = 1 ] && echo "    listen [::]:80;" )
    server_name ${DOMAIN};
    location ^~ /.well-known/acme-challenge/ { root ${WEBROOT}; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl;
$( [ $v6 = 1 ] && echo "    listen [::]:443 ssl;" )
    server_name ${DOMAIN};
    ssl_certificate     /etc/letsencrypt/live/${DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN}/privkey.pem;
EOF
  else cat <<EOF
server {
    listen 80;
$( [ $v6 = 1 ] && echo "    listen [::]:80;" )
    server_name ${DOMAIN};
EOF
  fi
  cat <<EOF
    root ${WEBROOT};
    index index.html;
    access_log /var/log/nginx/${DOMAIN}.access.log;
    error_log  /var/log/nginx/${DOMAIN}.error.log;
    gzip on;
    gzip_comp_level 6;
    gzip_types text/plain text/css application/javascript application/json image/svg+xml;
    location ^~ /.well-known/acme-challenge/ { try_files \$uri =404; }
    location ~ /\. { deny all; }
    location / {
        try_files \$uri /index.html;
        add_header Cache-Control "no-cache";
        add_header X-Content-Type-Options "nosniff";
    }
}
EOF
}

apache_conf() { # $1 = with-ssl(0/1)
  local logdir=/var/log/apache2; [ -d /var/log/httpd ] && logdir=/var/log/httpd
  local body
  body="    ServerName ${DOMAIN}
    DocumentRoot ${WEBROOT}
    DirectoryIndex index.html
    ErrorLog ${logdir}/${DOMAIN}.error.log
    CustomLog ${logdir}/${DOMAIN}.access.log combined
    <Directory ${WEBROOT}>
        Options -Indexes
        AllowOverride None
        Require all granted
    </Directory>
    <IfModule mod_deflate.c>
        AddOutputFilterByType DEFLATE text/html text/plain text/css application/javascript image/svg+xml
    </IfModule>
    <IfModule mod_headers.c>
        Header set Cache-Control \"no-cache\"
        Header set X-Content-Type-Options \"nosniff\"
    </IfModule>"
  printf '# %s — %s\n# Static single-file app. Remove with: bash install.sh uninstall\n' "$MARKER" "$DOMAIN"
  if [ "$1" = 1 ]; then
    printf '<VirtualHost *:80>\n    ServerName %s\n    DocumentRoot %s\n    RedirectMatch 301 ^/(?!\\.well-known/acme-challenge/)(.*)$ https://%s/$1\n</VirtualHost>\n' "$DOMAIN" "$WEBROOT" "$DOMAIN"
    printf '<VirtualHost *:443>\n%s\n    SSLEngine on\n    SSLCertificateFile /etc/letsencrypt/live/%s/fullchain.pem\n    SSLCertificateKeyFile /etc/letsencrypt/live/%s/privkey.pem\n</VirtualHost>\n' "$body" "$DOMAIN" "$DOMAIN"
  else
    printf '<VirtualHost *:80>\n%s\n</VirtualHost>\n' "$body"
  fi
}

CONF_FILE=""; [ "$KIND" = nginx ] && CONF_FILE="$NG_AVAIL"; [ "$KIND" = apache ] && CONF_FILE="$AP_CONF"

write_conf_and_reload() { # $1 = with-ssl ; keeps previous version on failure
  local prev=""; [ -f "$CONF_FILE" ] && { prev="$TMP/prev.conf"; cp -a "$CONF_FILE" "$prev"; }
  if [ "$KIND" = nginx ]; then nginx_conf "$1" > "$CONF_FILE"; else apache_conf "$1" > "$CONF_FILE"; fi
  chmod 0644 "$CONF_FILE"
  if [ "$KIND" = nginx ] && [ -n "$NG_LINK" ] && [ ! -e "$NG_LINK" ]; then ln -s "$CONF_FILE" "$NG_LINK"; fi
  if [ "$KIND" = apache ] && [ "$AP_DEBIAN" = 1 ] && have a2ensite; then a2ensite -q "$(basename "$CONF_FILE" .conf)" >/dev/null; fi
  local out
  if out="$(test_server "$KIND")"; then
    reload_server "$KIND"; return 0
  fi
  warn "config test failed:"; printf '%s\n' "$out" | sed 's/^/         /'
  if [ -n "$prev" ]; then cp -a "$prev" "$CONF_FILE"
  else
    [ "$KIND" = nginx ] && [ -n "$NG_LINK" ] && rm -f "$NG_LINK"
    [ "$KIND" = apache ] && [ "$AP_DEBIAN" = 1 ] && have a2dissite && a2dissite -q "$(basename "$CONF_FILE" .conf)" >/dev/null || true
    rm -f "$CONF_FILE"
  fi
  return 1
}

if [ "$MODE" = new-site ]; then
  mkdir -p "$WEBROOT"; chmod 0755 "$WEBROOT"
  place_files "$WEBROOT"; ok "app files placed in ${WEBROOT}"
  if write_conf_and_reload 0; then ok "${KIND} config added (${CONF_FILE}), tested and reloaded"
  else rm -rf "$WEBROOT"; stop "the new config did not pass ${KIND}'s test; it was removed again and ${KIND} was not reloaded"; fi
fi

# ---------------------------------------------------------------- https
HTTPS=0
if [ "$MODE" != existing-site ] && [ "${NO_HTTPS:-0}" != 1 ]; then
  if [ -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" ]; then HTTPS=1
  elif [ "$DNS_OK" = 1 ]; then
    say "HTTPS"
    if [ "$KIND" = apache ] && ! "$APACHE_CTL" -M 2>/dev/null | grep -q ssl_module; then
      warn "apache's mod_ssl is not enabled; enabling it would change the whole server, so HTTPS is skipped"
    else
      if ! have certbot; then
        info "installing certbot (the certificate tool only; no web-server plugin)"
        if have apt-get; then
          { DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot >/dev/null 2>&1 ||
            { apt-get update -qq >/dev/null 2>&1 && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot >/dev/null 2>&1; }; } || true
        elif have dnf; then dnf install -y -q certbot >/dev/null 2>&1 || true
        elif have yum; then yum install -y -q certbot >/dev/null 2>&1 || true; fi
      fi
      if have certbot; then
        RELOAD_HOOK="systemctl reload nginx"; [ "$KIND" = apache ] && RELOAD_HOOK="${APACHE_CTL} -k graceful"
        EMAIL_ARGS=(--register-unsafely-without-email); [ -n "${CERT_EMAIL:-}" ] && EMAIL_ARGS=(-m "$CERT_EMAIL")
        if certbot certonly --webroot -w "$WEBROOT" -d "$DOMAIN" --cert-name "$DOMAIN" \
             --non-interactive --agree-tos "${EMAIL_ARGS[@]}" --keep-until-expiring \
             --deploy-hook "$RELOAD_HOOK" >"$TMP/certbot.log" 2>&1; then
          HTTPS=1; ok "certificate issued for ${DOMAIN}"
        else
          warn "certificate request failed (site stays on plain HTTP):"; tail -5 "$TMP/certbot.log" | sed 's/^/         /'
        fi
      else
        warn "certbot could not be installed; HTTPS skipped"
      fi
    fi
  fi
  if [ "$HTTPS" = 1 ]; then
    if write_conf_and_reload 1; then ok "HTTPS enabled; http:// now redirects to https://"
    else warn "HTTPS config did not pass the test; kept the working HTTP config"; HTTPS=0; fi
  fi
fi

# ---------------------------------------------------------------- verify
say "Verify"
SCHEME=http; PORT=80; [ "$HTTPS" = 1 ] && { SCHEME=https; PORT=443; }
VERIFIED=0
sleep 2   # reloads are asynchronous
for ip in 127.0.0.1 127.0.0.1 $(server_ips | grep -v :); do
  rm -f "$TMP/check.html"
  curl -fsS -k --noproxy "*" --max-time 20 -o "$TMP/check.html" --resolve "${DOMAIN}:${PORT}:${ip}" "${SCHEME}://${DOMAIN}/" 2>/dev/null || true
  if [ -f "$TMP/check.html" ] && grep -q '<title>MAKRON' "$TMP/check.html"; then
    VERIFIED=1; ok "${SCHEME}://${DOMAIN}/ serves MAKRON (checked via ${ip})"; break
  fi
done
[ "$VERIFIED" = 1 ] || warn "could not confirm from this machine — open ${SCHEME}://${DOMAIN}/ in a browser"
say ""
say "Done. Open: ${SCHEME}://${DOMAIN}/"
[ "$MODE" = existing-site ] && say "HTTPS: issue the certificate for ${DOMAIN} from your panel (or certbot) if it does not have one yet."
[ -d "$BACKUP_DIR" ] && say "Backup: ${BACKUP_DIR}"
exit 0
