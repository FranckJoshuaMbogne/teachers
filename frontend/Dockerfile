# 1. Construction de la PWA
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# 2. Serveur web : Caddy (HTTPS automatique) sert la PWA et relaie /api et /admin vers Django
FROM caddy:2-alpine
COPY --from=build /app/dist /srv
