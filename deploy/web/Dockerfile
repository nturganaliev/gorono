FROM nginx:1.30.9-alpine
RUN apk add --no-cache openssl
COPY nginx.conf /etc/nginx/nginx.conf
COPY site.conf.template /etc/nginx/templates/site.conf.template
COPY 40-certificate.sh /docker-entrypoint.d/40-certificate.sh
RUN chmod +x /docker-entrypoint.d/40-certificate.sh && rm -f /etc/nginx/conf.d/default.conf
ENV NGINX_ENVSUBST_FILTER=^DOMAIN$
