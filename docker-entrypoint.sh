#!/bin/sh
# Starts ONE component (a ministry service or the gateway) under gunicorn.
# APP and PORT come from the environment (see docker-compose.yml). TLS is enabled when TLS_CERT/TLS_KEY are set.
set -eu
: "${APP:?APP is required, e.g. services.police.app:create_app()}"
: "${PORT:?PORT is required}"
TLS=""
if [ -n "${TLS_CERT:-}" ] || [ -n "${TLS_KEY:-}" ]; then
  if [ ! -r "${TLS_CERT:-}" ] || [ ! -r "${TLS_KEY:-}" ]; then
    echo "TLS_CERT / TLS_KEY not readable - run scripts/setup.sh first" >&2
    exit 1
  fi
  TLS="--certfile ${TLS_CERT} --keyfile ${TLS_KEY}"
fi
# One worker + threads: the rate limiter, cache, circuit breaker and SQLite connection live in process memory
# and must stay consistent. Scale out with more containers behind a load balancer, not more workers.
# shellcheck disable=SC2086
exec gunicorn --workers 1 --threads "${THREADS:-8}" --worker-tmp-dir /dev/shm \
     --bind "0.0.0.0:${PORT}" --access-logfile - --timeout 30 ${TLS} "${APP}"
