#!/usr/bin/env bash
set -euo pipefail

ACTION="install"
TARGET_DIR="/var/www/wealth-ui"
BASE_PATH="/wealth"
PORT="0"
SNIPPET_PATH="/etc/nginx/snippets/wealth_ui.conf"
SERVER_CONF_DIR="/etc/nginx/http.d"
PHP_FPM="127.0.0.1:9000"
DB_HOST="core-mariadb"
DB_PORT="3306"
DB_NAME="fints_wealth"
DB_USER="fints"
DB_PASS=""
HA_URL="http://127.0.0.1:8123"
HA_TOKEN=""
GITHUB_REF="main"
SOURCE_DIR=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --install) ACTION="install"; shift ;;
    --uninstall) ACTION="uninstall"; shift ;;
    --target-dir) TARGET_DIR="$2"; shift 2 ;;
    --base-path) BASE_PATH="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --snippet-path) SNIPPET_PATH="$2"; shift 2 ;;
    --server-conf-dir) SERVER_CONF_DIR="$2"; shift 2 ;;
    --php-fpm) PHP_FPM="$2"; shift 2 ;;
    --db-host) DB_HOST="$2"; shift 2 ;;
    --db-port) DB_PORT="$2"; shift 2 ;;
    --db-name) DB_NAME="$2"; shift 2 ;;
    --db-user) DB_USER="$2"; shift 2 ;;
    --db-pass) DB_PASS="$2"; shift 2 ;;
    --ha-url) HA_URL="$2"; shift 2 ;;
    --ha-token) HA_TOKEN="$2"; shift 2 ;;
    --github-ref) GITHUB_REF="$2"; shift 2 ;;
    --source-dir) SOURCE_DIR="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 1 ;;
  esac
done

BASE_PATH="/${BASE_PATH#/}"
BASE_PATH="${BASE_PATH%/}"
[ -z "$BASE_PATH" ] && BASE_PATH="/wealth"

if [ ! -d "$SERVER_CONF_DIR" ] && [ -d "/etc/nginx/conf.d" ]; then
  SERVER_CONF_DIR="/etc/nginx/conf.d"
fi

if [ "$ACTION" = "uninstall" ]; then
  rm -rf "$TARGET_DIR"
  rm -f "$SNIPPET_PATH" "${SERVER_CONF_DIR}/wealth_ui_server.conf"
  echo "Wealth & Portfolio Hub UI uninstalled cleanly."
  exit 0
fi

mkdir -p "$TARGET_DIR" "$(dirname "$SNIPPET_PATH")"

FILES=("index.html" "styles.css" "app.js" "api.php")
RAW_BASE="https://raw.githubusercontent.com/FaserF/ha-fints/${GITHUB_REF}/web_ui"

for f in "${FILES[@]}"; do
  if [ -n "$SOURCE_DIR" ] && [ -f "${SOURCE_DIR}/${f}" ]; then
    cp "${SOURCE_DIR}/${f}" "${TARGET_DIR}/${f}"
  else
    curl -fsSL "${RAW_BASE}/${f}" -o "${TARGET_DIR}/${f}"
  fi
done

escape_php() {
  printf '%s' "$1" | sed "s/'/\\\\'/g"
}

cat > "${TARGET_DIR}/config.local.php" <<EOF
<?php
return [
    'db_host' => '$(escape_php "$DB_HOST")',
    'db_port' => $((DB_PORT)),
    'db_name' => '$(escape_php "$DB_NAME")',
    'db_user' => '$(escape_php "$DB_USER")',
    'db_pass' => '$(escape_php "$DB_PASS")',
    'ha_url'  => '$(escape_php "$HA_URL")',
    'ha_token'=> '$(escape_php "$HA_TOKEN")',
];
EOF

chmod 755 "$TARGET_DIR"
chmod 644 "${TARGET_DIR}/index.html" "${TARGET_DIR}/styles.css" "${TARGET_DIR}/app.js" "${TARGET_DIR}/api.php"
chmod 600 "${TARGET_DIR}/config.local.php"

if id www-data >/dev/null 2>&1; then
  chown -R www-data:www-data "$TARGET_DIR"
elif id nginx >/dev/null 2>&1; then
  chown -R nginx:nginx "$TARGET_DIR"
fi

cat > "$SNIPPET_PATH" <<EOF
location = ${BASE_PATH} {
    return 301 ${BASE_PATH}/;
}

location ^~ ${BASE_PATH}/ {
    alias ${TARGET_DIR}/;
    index index.html;
    try_files \$uri \$uri/ ${BASE_PATH}/index.html;

    location ~ ^${BASE_PATH}/(.+\.php)$ {
        alias ${TARGET_DIR}/\$1;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME ${TARGET_DIR}/\$1;
        fastcgi_pass ${PHP_FPM};
    }
}
EOF

if [ "${PORT}" -gt 0 ] 2>/dev/null; then
  mkdir -p "$SERVER_CONF_DIR"
  cat > "${SERVER_CONF_DIR}/wealth_ui_server.conf" <<EOF
server {
    listen ${PORT};
    listen [::]:${PORT};
    server_name _;
    root ${TARGET_DIR};
    index index.html;

    location / {
        try_files \$uri \$uri/ /index.html;
    }

    location ~ \.php$ {
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME \$document_root\$fastcgi_script_name;
        fastcgi_pass ${PHP_FPM};
    }
}
EOF
else
  rm -f "${SERVER_CONF_DIR}/wealth_ui_server.conf"
fi

echo "Wealth & Portfolio Hub UI installed at ${TARGET_DIR} (base_path=${BASE_PATH}, port=${PORT})."
