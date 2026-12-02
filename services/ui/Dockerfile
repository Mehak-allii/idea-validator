# M1 Web UI: React app built (and component-tested) in a Node stage, served by non-root nginx.
FROM node:24-alpine AS build
WORKDIR /app
COPY app/package.json app/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY app/ ./
RUN npm test && npm run build

FROM nginxinc/nginx-unprivileged:1.27.3-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY --chmod=755 40-runtime-config.sh /docker-entrypoint.d/40-runtime-config.sh
USER root
RUN apk upgrade --no-cache && chown -R 101:101 /usr/share/nginx/html
USER 101
EXPOSE 8080
