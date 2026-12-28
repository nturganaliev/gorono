#!/bin/bash
# Encrypted backups. Only the private key opens them, and it is not kept on this server.
#   keygen          print a new key pair
#   now             make a backup
#   schedule        make one every day at BACKUP_TIME (the default)
#   test FILE       check that a backup can be restored; the private key comes from stdin
#   restore FILE    replace the database with a backup; the private key comes from stdin
set -euo pipefail

DUMP=/work/db.dump
sql() { psql -X -q -At -v ON_ERROR_STOP=1 -d "$1" -c "$2"; }
fail() { echo "$1" >&2; exit 1; }

load() { # load DUMP into a new database called $1
    sql postgres "DROP DATABASE IF EXISTS $1 WITH (FORCE)"
    sql postgres "CREATE DATABASE $1"
    pg_restore --exit-on-error -d "$1" "$DUMP"
    [ -n "$(sql "$1" 'SELECT version_num FROM alembic_version')" ] || fail "The copy is empty"
}

backup() {
    [[ "$BACKUP_PUBLIC_KEY" == age1* ]] || fail "Set BACKUP_PUBLIC_KEY in deploy/.env"
    local name
    name="gorono-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
    pg_dump -Fc -d gorono -f "$DUMP"
    # A backup that was never restored is only a hope.
    load gorono_backup_check
    sql postgres "DROP DATABASE gorono_backup_check"
    age -r "$BACKUP_PUBLIC_KEY" -o "/backups/$name.partial" "$DUMP"
    rm -f "$DUMP"
    mv "/backups/$name.partial" "/backups/$name"
    touch /backups/last-success
    # Only after a success, so old copies stay while new ones fail.
    find /backups -maxdepth 1 -name 'gorono-*.dump.age' -mtime "+$BACKUP_KEEP_DAYS" -delete
    find /backups -maxdepth 1 -name '*.partial' -mmin +60 -delete
    echo "Backup ready: $name"
}

decrypt() {
    local file="/backups/${1##*/}"
    [ -f "$file" ] || fail "No such backup: ${1##*/}"
    age -d -i - -o "$DUMP" "$file" || fail "This key does not open this backup"
}

restore() {
    local busy old
    busy=$(sql postgres "SELECT count(*) FROM pg_stat_activity WHERE usename = 'gorono_app'")
    [ "$busy" = 0 ] || fail "Stop the app first: docker compose stop web backend worker"
    decrypt "$1"
    load gorono_restored
    old="gorono_before_$(date -u +%Y%m%d_%H%M%S)"
    sql postgres "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'gorono'" >/dev/null
    sql postgres "ALTER DATABASE gorono RENAME TO $old"
    sql postgres "ALTER DATABASE gorono_restored RENAME TO gorono"
    echo "Restored. The previous database is kept as $old."
}

pause() { sleep "$1" & wait $!; }  # unlike a plain sleep, stops when the container does

schedule() {
    local wait today
    while :; do
        # Straight away if none was made in the last day, for example while the server was off.
        if [ -n "$(find /backups -maxdepth 1 -name last-success -mmin -1440)" ]; then
            today=$(date -d "$(date +%Y-%m-%d) $BACKUP_TIME" +%s)
            wait=$((today - $(date +%s)))
            [ "$wait" -gt 0 ] || wait=$((wait + 86400))
            pause "$wait"
        fi
        # In its own process, so a failure ends that and not the schedule.
        bash "$0" now || { echo "Backup failed; trying again in an hour" >&2; pause 3600; }
    done
}

umask 022
trap 'rm -f "$DUMP"' EXIT
trap 'exit 143' TERM INT
# Two at once would use the same temporary database.
one_at_a_time() { exec 9>/backups/.lock; flock 9; }
case "${1:-}" in
    keygen) age-keygen ;;
    now) one_at_a_time; backup ;;
    schedule) schedule ;;
    test)
        one_at_a_time
        decrypt "${2:?Which file?}"
        load gorono_backup_check
        sql postgres "DROP DATABASE gorono_backup_check"
        echo "This backup can be restored."
        ;;
    restore) one_at_a_time; restore "${2:?Which file?}" ;;
    *) fail "Unknown command: ${1:-}" ;;
esac
