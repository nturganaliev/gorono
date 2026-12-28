#!/bin/sh
# Creates deploy/.env with fresh secrets. Never changes one that exists.
set -eu
cd "$(dirname "$0")"
if [ -e .env ]; then
    echo "deploy/.env already exists; nothing changed." >&2
    exit 1
fi
umask 077
secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
sed -e "s/^OWNER_DB_PASSWORD=.*/OWNER_DB_PASSWORD=$(secret)/" \
    -e "s/^APP_DB_PASSWORD=.*/APP_DB_PASSWORD=$(secret)/" \
    -e "s/^JWT_SECRET=.*/JWT_SECRET=$(secret)/" env.example > .env
echo "Created deploy/.env. Now fill in DOMAIN, SMTP_*, ALERT_EMAIL and BACKUP_PUBLIC_KEY."
