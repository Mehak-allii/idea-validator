# Non-root nginx (runs as uid 101), pinned version
FROM nginxinc/nginx-unprivileged:1.27.3-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY public/ /usr/share/nginx/html/
COPY --chmod=755 40-runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
USER root
RUN apk upgrade --no-cache && chown -R 101:101 /usr/share/nginx/html
USER 101
EXPOSE 8080
