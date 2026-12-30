#!/bin/sh
# Connects the site to a mailbox that sends its letters. Run on the server: sh deploy/mail.sh
# The settings are tried first; deploy/.env changes only after a test letter has gone out.
set -eu
cd "$(dirname "$0")"
[ -f .env ] || { echo "deploy/.env is missing: run setup.sh first." >&2; exit 1; }

ask() { # ask "question" "default"
    printf '%s%s: ' "$1" "${2:+ [$2]}" >&2
    IFS= read -r answer
    printf '%s' "${answer:-$2}"
}

echo "Which mailbox will send the letters of the site?"
echo "For Gmail you need an app password (16 letters), not the usual password:"
echo "https://myaccount.google.com/apppasswords (2-Step Verification must be on)."
echo
SMTP_FROM=$(ask "Email address" "")
case "$SMTP_FROM" in
    *[!A-Za-z0-9.@_+-]* | *@*@* | "" | @* | *@) echo "This is not an email address." >&2; exit 1 ;;
    *@*) ;;
    *) echo "This is not an email address." >&2; exit 1 ;;
esac
SMTP_HOST=$(ask "Mail server" "smtp.gmail.com")
SMTP_PORT=$(ask "Port, 587 or 465" "587")
case "$SMTP_HOST" in *[!A-Za-z0-9.-]* | "") echo "This is not a server name." >&2; exit 1 ;; esac
case "$SMTP_PORT" in 587 | 465) ;; *) echo "The port must be 587 or 465." >&2; exit 1 ;; esac
SMTP_USERNAME=$SMTP_FROM

printf 'App password (nothing appears while you type): ' >&2
[ ! -t 0 ] || { trap 'stty echo' EXIT; trap 'exit 1' INT TERM; stty -echo; }
IFS= read -r SMTP_PASSWORD
[ ! -t 0 ] || { stty echo; trap - EXIT INT TERM; }
echo >&2
# Google shows its app passwords in groups of four letters; the spaces are not a part of them.
[ "$SMTP_HOST" != smtp.gmail.com ] || SMTP_PASSWORD=$(printf '%s' "$SMTP_PASSWORD" | tr -d ' ')
case "$SMTP_PASSWORD" in
    "") echo "The password is empty; nothing changed." >&2; exit 1 ;;
    *"'"* | *"\\"*) echo "A password with ' or \\ cannot be stored; choose another." >&2; exit 1 ;;
esac
export SMTP_FROM SMTP_HOST SMTP_PORT SMTP_USERNAME SMTP_PASSWORD

echo "Sending a test letter to $SMTP_FROM ..."
docker compose exec -T -e SMTP_FROM -e SMTP_HOST -e SMTP_PORT -e SMTP_USERNAME -e SMTP_PASSWORD \
    worker python - <<'PYTHON' || { echo "Nothing was changed on the site." >&2; exit 1; }
import smtplib
import sys
from email.message import EmailMessage

from app.core.config import get_settings
from app.services.mail import send_smtp

letter = EmailMessage()
letter["To"] = get_settings().smtp_from
letter["Subject"] = "Платформа Гороно: почта подключена"
letter.set_content(
    "Почта подключена. Теперь сайт отправляет с этого адреса приглашения, "
    "ссылки для пароля и напоминания.\n"
)
try:
    send_smtp(letter)
except smtplib.SMTPAuthenticationError:
    sys.exit("The mailbox refused the password. Gmail accepts only an app password.")
except OSError as error:
    sys.exit(f"The letter could not be sent: {type(error).__name__}")
PYTHON

umask 077
cp .env .env.before-mail
# Through the environment, so the password is never an argument that others could see.
ALERT_EMAIL=$(sed -n 's/^ALERT_EMAIL=//p' .env | tail -n 1)
export ALERT_EMAIL="${ALERT_EMAIL:-$SMTP_FROM}"
awk '
    BEGIN { n = split("SMTP_HOST SMTP_PORT SMTP_USERNAME SMTP_PASSWORD SMTP_FROM ALERT_EMAIL", names, " ")
            for (i = 1; i <= n; i++) ours[names[i]] = 1 }
    { name = $0; sub(/=.*/, "", name); if (!(name in ours)) print }
    END { for (i = 1; i <= n; i++) {
            value = ENVIRON[names[i]]
            print names[i] "=" (names[i] == "SMTP_PASSWORD" ? "\047" value "\047" : value) } }
' .env.before-mail > .env.new
mv .env.new .env
rm .env.before-mail
docker compose up -d --wait backend worker
echo "MAIL IS READY. Look for the test letter in $SMTP_FROM."
