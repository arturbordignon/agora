# AGORA web app served by nginx, which also proxies /v1 to the API so the
# session cookie stays same-origin. Build from the repository root:
#   docker build -f deployments/docker/web.Dockerfile -t agora-web .
FROM node:24-alpine AS build
RUN corepack enable
WORKDIR /src
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY packages/api-client/package.json packages/api-client/package.json
RUN pnpm install --frozen-lockfile --filter @agora/web...
COPY packages/api-client packages/api-client
COPY apps/web apps/web
RUN pnpm --filter @agora/web build

FROM nginx:1.29-alpine
COPY deployments/docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/apps/web/dist /usr/share/nginx/html
EXPOSE 8080
