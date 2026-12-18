#!/usr/bin/env bash
# Exercise a disposable CI host with Compose, Nginx, OpenSSL, curl and sudo.
set -euo pipefail
cd "$(dirname "$0")/../.."
temp=$(mktemp -d)
host=pilot.hstu.invalid
export HSTU_ORIGIN="https://$host"
export COMPOSE_PROJECT_NAME="hstupilot$$"
compose=(docker compose -f cms/deploy/compose.yaml)
stop() {
    if [[ -f "$temp/nginx.pid" ]]; then
        sudo nginx -p "$temp/" -c "$temp/nginx.conf" -s quit || true
    fi
    "${compose[@]}" down --volumes
    rm -rf "$temp"
}
trap stop EXIT
"${compose[@]}" up --build -d
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=$host" \
    -addext "subjectAltName=DNS:$host" -keyout "$temp/key.pem" -out "$temp/cert.pem" 2>/dev/null
{
    printf 'pid %s/nginx.pid;\nerror_log stderr warn;\nevents {}\nhttp {\naccess_log off;\n' "$temp"
    sed -e "s/hstu-repository.moh.gov.jm/$host/g" \
        -e 's/listen 80;/listen 127.0.0.1:8090;/' \
        -e 's/listen 443 ssl;/listen 127.0.0.1:8443 ssl;/' \
        -e "s|/etc/ssl/hstu/fullchain.pem|$temp/cert.pem|g" \
        -e "s|/etc/ssl/hstu/privkey.pem|$temp/key.pem|g" cms/deploy/nginx.conf.example
    printf '}\n'
} > "$temp/nginx.conf"
sudo nginx -t -p "$temp/" -c "$temp/nginx.conf"
sudo nginx -p "$temp/" -c "$temp/nginx.conf"
fetch=(curl --noproxy '*' --fail --silent --show-error --cacert "$temp/cert.pem"
    --connect-to "$host:443:127.0.0.1:8443" --retry 25 --retry-delay 2 --retry-all-errors)
"${fetch[@]}" "$HSTU_ORIGIN/cms-generation" > "$temp/generation"
"${fetch[@]}" --dump-header "$temp/headers" "$HSTU_ORIGIN/admin/" --output /dev/null
grep -Eqi '^location: /admin/login' "$temp/headers"
grep -Eqi '^strict-transport-security: max-age=31536000' "$temp/headers"
"${fetch[@]}" "$HSTU_ORIGIN/research-catalogue.json" --output "$temp/catalogue.json"
python3 -c 'import json,sys; assert len(json.load(open(sys.argv[1]))["records"]) == 276' "$temp/catalogue.json"
test "$("${compose[@]}" exec -T repository id -u)" = 10001
backup=$("${compose[@]}" exec -T repository python -m cms backup)
"${compose[@]}" up --force-recreate --no-build -d
"${fetch[@]}" "$HSTU_ORIGIN/cms-generation" > "$temp/restarted"
cmp "$temp/generation" "$temp/restarted"
"${compose[@]}" exec -T repository python -m cms verify-backup "/var/lib/hstu/backups/$backup"
printf 'HTTPS, protected staff route, research records and persistent backup after container recreation passed.\n'
