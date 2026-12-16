# The Next.js frontend: built once (no API needed while building), served by the standalone Node server.
FROM node:22-slim AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-slim
WORKDIR /web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=8501 HOSTNAME=0.0.0.0
# The image's `node` user (uid 1000) runs it; only the cache folder is writable.
COPY --from=build /web/public ./public
COPY --from=build /web/.next/standalone ./
COPY --from=build /web/.next/static ./.next/static
RUN mkdir -p .next/cache && chown -R node:node .next/cache
USER node
EXPOSE 8501
CMD ["node", "server.js"]
