#!/usr/bin/env bash
# Creates the parcelry-secrets Secret with freshly generated values.
# Nothing is written to disk. Existing secrets are left alone unless --rotate.
set -euo pipefail

NAMESPACE="${NAMESPACE:-parcelry}"
ROTATE=0
[[ "${1:-}" == "--rotate" ]] && ROTATE=1

if kubectl -n "$NAMESPACE" get secret parcelry-secrets >/dev/null 2>&1; then
  if [[ "$ROTATE" -eq 0 ]]; then
    echo "secret parcelry-secrets already exists in $NAMESPACE (use --rotate to replace)"
    exit 0
  fi
  kubectl -n "$NAMESPACE" delete secret parcelry-secrets
fi

rand() { openssl rand -hex "${1:-24}"; }

kubectl -n "$NAMESPACE" create secret generic parcelry-secrets \
  --from-literal=CORE_DB_PASSWORD="$(rand)" \
  --from-literal=INVENTORY_DB_PASSWORD="$(rand)" \
  --from-literal=SHIPPING_DB_PASSWORD="$(rand)" \
  --from-literal=MAILER_DB_PASSWORD="$(rand)" \
  --from-literal=RABBITMQ_PASSWORD="$(rand)" \
  --from-literal=JWT_SECRET="$(rand 32)" \
  --from-literal=SERVICE_AUTH_SECRET="$(rand 32)" \
  --from-literal=INTERNAL_API_TOKEN="$(rand 32)" \
  --from-literal=CARRIER_SANDBOX_API_KEY="$(rand)" \
  --from-literal=BOOTSTRAP_ADMIN_PASSWORD="$(rand 16)"
