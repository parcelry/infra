#!/usr/bin/env bash
# Runs the order-flow smoke test as a Job inside the cluster and streams its log.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
NAMESPACE="${NAMESPACE:-parcelry}"

kubectl -n "$NAMESPACE" delete job e2e-order-flow --ignore-not-found --wait=true >/dev/null
kubectl apply -k "$ROOT/k8s/e2e" >/dev/null
kubectl -n "$NAMESPACE" wait --for=condition=Ready pod -l job-name=e2e-order-flow --timeout=120s >/dev/null 2>&1 || true
kubectl -n "$NAMESPACE" logs -f job/e2e-order-flow || true

for _ in $(seq 1 30); do
  succeeded="$(kubectl -n "$NAMESPACE" get job e2e-order-flow -o jsonpath='{.status.succeeded}')"
  failed="$(kubectl -n "$NAMESPACE" get job e2e-order-flow -o jsonpath='{.status.failed}')"
  [[ "$succeeded" == "1" ]] && { echo "e2e: passed"; exit 0; }
  [[ -n "$failed" && "$failed" != "0" ]] && { echo "e2e: FAILED"; exit 1; }
  sleep 2
done
echo "e2e: job did not finish"; exit 1
