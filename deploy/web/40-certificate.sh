#!/bin/sh
# nginx cannot start without a certificate, and Let's Encrypt needs nginx running to give one.
set -eu
if [ ! -s /certs/fullchain.pem ] || [ ! -s /certs/privkey.pem ]; then
    echo "No certificate yet: making a temporary one. Browsers will warn about it."
    openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=$DOMAIN" \
        -addext "subjectAltName=DNS:$DOMAIN" \
        -keyout /certs/privkey.pem -out /certs/fullchain.pem 2>/dev/null
    chmod 600 /certs/privkey.pem
fi
# Pick up new certificates without a restart.
(
    seen=$(stat -c %Y /certs/fullchain.pem)
    while sleep 10; do
        changed=$(stat -c %Y /certs/fullchain.pem)
        [ "$changed" = "$seen" ] || nginx -s reload
        seen=$changed
    done
) &
