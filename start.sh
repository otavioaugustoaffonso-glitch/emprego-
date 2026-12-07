#!/bin/sh
# Sobe a API (com o agendador embutido) e a tela no mesmo contêiner.
# Se qualquer um dos dois parar, o contêiner encerra e a plataforma o reinicia.
set -e
cd /app/backend
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips='*' &
API=$!
cd /app/web
node server.js &
WEB=$!
trap 'kill $API $WEB 2>/dev/null' TERM INT
while kill -0 $API 2>/dev/null && kill -0 $WEB 2>/dev/null; do sleep 5; done
echo "Um dos processos parou; encerrando para reinício." >&2
kill $API $WEB 2>/dev/null
exit 1
