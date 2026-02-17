#!/usr/bin/env bash
# Opens the console on http://localhost:8080 (and optionally Mailpit / RabbitMQ UIs).
set -euo pipefail
NAMESPACE="${NAMESPACE:-parcelry}"
trap 'kill 0' EXIT
kubectl -n "$NAMESPACE" port-forward svc/web-console 8080:80 &
if [[ "${1:-}" == "--all" ]]; then
  kubectl -n "$NAMESPACE" port-forward svc/mailpit 8025:8025 &
  kubectl -n "$NAMESPACE" port-forward svc/rabbitmq 15672:15672 &
fi
wait
