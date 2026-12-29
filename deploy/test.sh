#!/bin/bash
# Rehearses production on this computer, apart from any real installation: install, sign in,
# back up, lose data, restore. Needs Docker, curl, and ports 18080 and 18443. Removes everything.
set -euo pipefail
cd "$(dirname "$0")"

DOMAIN=gorono.test
TMP=$(mktemp -d)
NATIVE_TMP=$(cygpath -m "$TMP" 2>/dev/null || echo "$TMP")
compose() { # Git Bash on Windows would rewrite paths inside containers
    MSYS_NO_PATHCONV=1 docker compose -p gorono-rehearsal --env-file "$NATIVE_TMP/.env" \
        -f compose.yml -f "$NATIVE_TMP/override.yml" "$@"
}
cleanup() {
    status=$?
    [ "$status" = 0 ] || compose logs --tail 40 || true
    compose run --rm --no-deps --entrypoint sh backup -c 'rm -rf /backups/* /backups/.lock' >/dev/null 2>&1 || true
    compose --profile letsencrypt down -v --remove-orphans >/dev/null 2>&1 || true
    docker image rm gorono-{backend,frontend,web,backup}:rehearsal >/dev/null 2>&1 || true
    rm -rf "$TMP"
    [ "$status" = 0 ] && echo "Rehearsal passed" || echo "Rehearsal FAILED"
}
trap cleanup EXIT
step() { echo "== $1"; }
expect() { # expect "what" wanted actual
    [ "$2" = "$3" ] || { echo "$1: expected '$2', got '$3'" >&2; exit 1; }
    echo "ok: $1"
}
site() { # curl the site as a browser would, whatever port it is on here
    curl -sk --connect-to "$DOMAIN:443:127.0.0.1:18443" --connect-to "$DOMAIN:80:127.0.0.1:18080" "$@"
}
code() { site -o /dev/null -w '%{http_code}' "$@"; }
owner_sql() { compose exec -T db psql -U gorono_owner -d gorono -AtXc "$1"; }
app_sql() { compose exec -T db psql -U gorono_app -d gorono -AtXc "$1" 2>&1 || true; }
contains() { case "$2" in *"$3"*) echo "ok: $1" ;; *) echo "$1: got '$2'" >&2; exit 1 ;; esac; }

step "Settings"
cp setup.sh env.example "$TMP/"
sh "$TMP/setup.sh"
sh "$TMP/setup.sh" 2>/dev/null && { echo "setup.sh replaced the settings" >&2; exit 1; }
set_value() { sed -i "s|^$1=.*|$1=$2|" "$TMP/.env"; }
set_value DOMAIN "$DOMAIN"
set_value COMPOSE_PROFILES ""
set_value SMTP_HOST mailpit
set_value SMTP_PORT 1025
set_value SMTP_FROM noreply@gorono.test
set_value BACKUP_DIR "$NATIVE_TMP/backups"
printf 'HTTP_PORT=127.0.0.1:18080\nHTTPS_PORT=127.0.0.1:18443\nRELEASE=rehearsal\n' >> "$TMP/.env"
mkdir "$TMP/backups"
# A test mailbox has no certificate, so only here the worker may send without encryption.
cat > "$TMP/override.yml" <<'YAML'
services:
  worker:
    environment: {APP_ENV: test, SMTP_USE_TLS: "false"}
  mailpit:
    image: axllent/mailpit:v1.35.1
    networks: [public]
  # The test version of Let's Encrypt. It visits the site to check who owns it.
  pebble:
    image: ghcr.io/letsencrypt/pebble:2.10.3
    command: ["-config", "/pebble.json", "-strict"]
    # By default it refuses 5% of requests at random, and certbot retries each only once.
    environment: {PEBBLE_VA_NOSLEEP: "1", PEBBLE_WFE_NONCEREJECT: "0"}
    volumes: ["./pebble.json:/pebble.json:ro"]
    networks: [public]
  web:
    networks: {public: {aliases: [gorono.test]}}
  certbot:
    volumes: ["./certbot.ini:/etc/letsencrypt/cli.ini:ro"]
YAML
sed -i "s|\./|$NATIVE_TMP/|" "$TMP/override.yml"
cat > "$TMP/pebble.json" <<'JSON'
{"pebble": {"listenAddress": "0.0.0.0:14000", "managementListenAddress": "0.0.0.0:15000",
 "certificate": "test/certs/localhost/cert.pem", "privateKey": "test/certs/localhost/key.pem",
 "httpPort": 80, "tlsPort": 443}}
JSON
printf 'server = https://pebble:14000/dir\nno-verify-ssl = true\n' > "$TMP/certbot.ini"

step "Install"
compose build --quiet
compose run --rm --no-deps -T backup keygen > "$TMP/private.key" 2>/dev/null
compose run --rm --no-deps -T backup keygen > "$TMP/wrong.key" 2>/dev/null
set_value BACKUP_PUBLIC_KEY "$(sed -n 's/^# public key: //p' "$TMP/private.key")"
compose up -d --wait --wait-timeout 240 --quiet-pull 2>/dev/null

step "Web server"
expect "http leads to https" "301 https://$DOMAIN/ru" "$(site -o /dev/null -w '%{http_code} %{redirect_url}' "http://$DOMAIN/ru")"
expect "the site opens" 200 "$(code "https://$DOMAIN/ru/login")"
expect "the API is ready" 200 "$(code "https://$DOMAIN/api/v1/health/ready")"
expect "API documentation is off" 404 "$(code "https://$DOMAIN/api/v1/openapi.json")"
expect "unknown names get no answer" 000 "$(curl -sk -o /dev/null -w '%{http_code}' https://127.0.0.1:18443/ || true)"
expect "old TLS is refused" 000 "$(code --tls-max 1.1 "https://$DOMAIN/" || true)"
headers=$(site -D - -o /dev/null "https://$DOMAIN/ru/login" | tr '[:upper:]' '[:lower:]')
for header in strict-transport-security content-security-policy x-content-type-options x-frame-options referrer-policy; do
    contains "$header is sent" "$headers" "$header:"
done
contains "API answers are not cached" "$(site -D - -o /dev/null "https://$DOMAIN/api/v1/schools" | tr '[:upper:]' '[:lower:]')" "cache-control: no-store"

step "Certificate"
compose --profile letsencrypt up -d certbot 2>/dev/null
for _ in $(seq 60); do
    issued=$(compose exec -T web sh -c "echo | openssl s_client -connect 127.0.0.1:443 -servername $DOMAIN 2>/dev/null | openssl x509 -noout -issuer")
    case "$issued" in *Pebble*) break ;; esac
    sleep 1
done
contains "a real certificate replaces the temporary one" "$issued" "Pebble"
expect "the site still opens" 200 "$(code "https://$DOMAIN/ru/login")"

step "Accounts"
password=$(od -An -N12 -tx1 /dev/urandom | tr -d ' \n')
echo "$password" | compose exec -T backend python -m app.cli create-admin \
    --email rehearsal@example.org --last-name Test --first-name Admin
post() { # post path json [header]
    site -D "$TMP/headers" -H 'Content-Type: application/json' -H "${3:-X-None: 1}" -d "$2" "https://$DOMAIN/api/v1/$1"
}
field() { sed -n "s/.*\"$1\":\"\([^\"]*\)\".*/\1/p"; }
app_code() { # what the phone app would show, $1 half-minutes from now
    echo "$secret" | compose exec -T backend python -c "import sys, time
from app.core import totp
print(totp.code_at(sys.stdin.readline().strip(), int(time.time()) // totp.PERIOD + $1))"
}
login() { # login [code]
    post auth/login "{\"email\":\"rehearsal@example.org\",\"password\":\"$password\"${1:+,\"code\":\"$1\"}}"
}
token=$(login | field access_token)
[ -n "$token" ] || { echo "No login" >&2; exit 1; }
contains "the login cookie is protected" "$(grep -i '^set-cookie' "$TMP/headers")" "HttpOnly; Max-Age=1209600; Path=/api/v1/auth; SameSite=strict; Secure"
expect "an administrator needs a second step" 403 "$(code -H "Authorization: Bearer $token" "https://$DOMAIN/api/v1/admin/users")"
secret=$(post auth/second-step/setup '{}' "Authorization: Bearer $token" | field secret)
token=$(post auth/second-step/confirm "{\"code\":\"$(app_code 0)\"}" "Authorization: Bearer $token" | field access_token)
contains "the password alone no longer signs in" "$(login)" second_step_required
school() {
    code -H "Authorization: Bearer $token" -H 'Content-Type: application/json' \
        -d "{\"code\":\"$1\",\"name_ru\":\"$1\",\"name_ky\":\"$1\"}" "https://$DOMAIN/api/v1/admin/schools"
}
expect "a school is created" 201 "$(school before)"
expect "a search works" 200 "$(code -H "Authorization: Bearer $token" "https://$DOMAIN/api/v1/admin/users?q=SECRETNAME")"
expect "a password reset is asked for" 202 "$(code -H 'Content-Type: application/json' -d '{"email":"rehearsal@example.org"}' "https://$DOMAIN/api/v1/auth/password/forgot")"
for _ in $(seq 20); do
    sent=$(owner_sql "SELECT count(*) FROM email_deliveries WHERE status = 'SENT'")
    [ "$sent" = 1 ] && break
    sleep 1
done
expect "the email is sent" 1 "$sent"
expect "names and addresses stay out of the logs" 0 "$(compose logs 2>/dev/null | grep -cE 'SECRETNAME|rehearsal@example' || true)"
faked=$(code -H 'X-Forwarded-For: 203.0.113.77' "https://$DOMAIN/api/v1/health/live")
expect "a visitor cannot fake an address" "200 0" "$faked $(compose logs web 2>/dev/null | grep -c 203.0.113.77 || true)"
visitor=$(compose logs --no-log-prefix web 2>/dev/null | grep '/api/v1/auth/login' | tail -1 | cut -d' ' -f1)
counted=$(compose exec -T redis redis-cli --scan --pattern "*$(printf %s "$visitor" | sha256sum | cut -c1-64)")
contains "limits count each visitor, not the web server" "$counted" "ratelimit:production:"

step "Database"
contains "the app cannot drop tables" "$(app_sql 'DROP TABLE audit_events')" "must be owner"
contains "the app cannot remove protections" "$(app_sql 'ALTER TABLE audit_events DISABLE TRIGGER ALL')" "must be owner"
contains "the app cannot rewrite the audit log" "$(app_sql "UPDATE audit_events SET action = 'x'")" "cannot change"
expect "the database is not reachable from outside" "" "$(compose port db 5432 2>/dev/null | grep -v ':0$' || true)"

step "Backup"
compose exec -T backup bash /usr/local/bin/gorono-backup.sh now
file=$(basename "$(ls -t "$TMP"/backups/gorono-*.dump.age | head -1)")
contains "the backup is encrypted" "$(head -c 21 "$TMP/backups/$file")" "age-encryption.org/v1"
compose exec -T backend python -m app.cli status
backup() { compose run --rm --no-deps -T backup "$@" 2>&1 || true; }
contains "the wrong key does not open it" "$(backup test "$file" < "$TMP/wrong.key")" "does not open"
contains "the right key does" "$(backup test "$file" < "$TMP/private.key")" "can be restored"

step "Disaster and recovery"
expect "a later change" 201 "$(school after)"
# As after an update that went wrong: this code does not know the database's version.
owner_sql "UPDATE alembic_version SET version_num = '9999'" >/dev/null
contains "no restore under a running app" "$(backup restore "$file" < "$TMP/private.key")" "Stop the app first"
compose stop web backend worker 2>/dev/null
contains "the database is restored" "$(backup restore "$file" < "$TMP/private.key")" "Restored."
compose up -d --wait --wait-timeout 240 2>/dev/null
expect "the data is as it was" before "$(owner_sql 'SELECT string_agg(code, $$,$$) FROM schools')"
token=$(login "$(app_code 1)" | field access_token)
expect "the app can still write" 201 "$(school again)"
contains "and still cannot drop tables" "$(app_sql 'DROP TABLE audit_events')" "must be owner"
