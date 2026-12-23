#!/bin/sh
set -eu

: "${PORT:=10000}"

python -m alembic upgrade head
envsubst '${PORT}' < /etc/nginx/templates/default.conf.template > /etc/nginx/conf.d/default.conf
nginx -t

python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
uvicorn_pid=$!
nginx -g "daemon off;" &
nginx_pid=$!

shutdown() {
    kill -TERM "$nginx_pid" "$uvicorn_pid" 2>/dev/null || true
    wait "$nginx_pid" 2>/dev/null || true
    wait "$uvicorn_pid" 2>/dev/null || true
}

trap shutdown INT TERM
wait "$nginx_pid"
