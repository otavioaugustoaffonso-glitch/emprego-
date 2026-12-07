# Imagem única (tela + API + agendador) para hospedar em um só serviço: Railway, Render, Fly.io…
# Banco: PostgreSQL externo (ex.: Supabase) em DATABASE_URL. Não precisa de Redis.
# Para o ambiente completo com Celery/Redis, use docker-compose.yml.

FROM node:22-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 BACKEND_URL=http://127.0.0.1:8000
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM node:22-slim AS node

FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    TASK_MODE=embedded NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=node /usr/local/bin/node /usr/local/bin/node

WORKDIR /app/backend
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/ .

WORKDIR /app/web
COPY --from=web /web/.next/standalone ./
COPY --from=web /web/.next/static ./.next/static
COPY --from=web /web/public ./public

COPY start.sh /app/start.sh
RUN chmod +x /app/start.sh && useradd --create-home --uid 1000 jobfinder && chown -R jobfinder /app
USER jobfinder
EXPOSE 3000
CMD ["/app/start.sh"]
