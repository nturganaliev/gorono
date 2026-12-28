FROM postgres:16.16-alpine3.25
RUN apk add --no-cache age
COPY gorono-backup.sh /usr/local/bin/gorono-backup.sh
ENTRYPOINT ["bash", "/usr/local/bin/gorono-backup.sh"]
CMD ["schedule"]
