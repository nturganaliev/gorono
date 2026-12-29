#!/bin/sh
# Gets the first certificate, then renews it when needed.
set -eu
contact="--register-unsafely-without-email"
[ -z "$EMAIL" ] || contact="--email $EMAIL"
while :; do
    pause=43200
    # shellcheck disable=SC2086
    certbot certonly --webroot -w /acme -d "$DOMAIN" --agree-tos --non-interactive \
        --keep-until-expiring $contact \
        --deploy-hook 'cp -L "$RENEWED_LINEAGE/privkey.pem" /certs/privkey.pem &&
            chmod 600 /certs/privkey.pem &&
            cp -L "$RENEWED_LINEAGE/fullchain.pem" /certs/fullchain.pem' || {
        # Let's Encrypt allows five failures an hour.
        pause=1200
        echo "No certificate this time; trying again in 20 minutes."
    }
    sleep "$pause"
done
