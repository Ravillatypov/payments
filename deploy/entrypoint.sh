#!/bin/sh
set -e

if [ "$1" = "api" ] || [ "$1" = "migrate" ]; then
  echo "Running migrations..."
  alembic upgrade head
fi

case "$1" in
  api)
    exec uvicorn payment_service.main:app --host 0.0.0.0 --port 8000
    ;;
  api-reload)
    exec uvicorn payment_service.main:app --host 0.0.0.0 --port 8000 --reload
    ;;
  consumer)
    exec python -m payment_service consumer
    ;;
  outbox)
    exec python -m payment_service outbox
    ;;
  webhook-sender)
    exec python -m payment_service webhook-sender
    ;;
  migrate)
    exit 0
    ;;
  *)
    exec "$@"
    ;;
esac
