#!/usr/bin/env bash
# Usage: scripts/deploy.sh <overlay>   e.g. scripts/deploy.sh gke
set -euo pipefail

OVERLAY="${1:?overlay name required (gke|staging|production)}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/k8s/overlays/$OVERLAY"
[[ -d "$DIR" ]] || { echo "unknown overlay: $OVERLAY" >&2; exit 2; }

NAMESPACE="$(awk '/^namespace:/ {print $2}' "$DIR/kustomization.yaml")"
export NAMESPACE

echo "context:   $(kubectl config current-context)"
echo "namespace: $NAMESPACE"
if [[ "${ASSUME_YES:-}" != "1" ]]; then
  read -r -p "deploy overlay '$OVERLAY' here? [y/N] " answer
  [[ "$answer" == "y" ]] || exit 1
fi

kubectl get namespace "$NAMESPACE" >/dev/null 2>&1 || kubectl create namespace "$NAMESPACE"
"$ROOT/scripts/gen-secrets.sh"
kubectl apply -k "$DIR"

echo "waiting for data stores..."
kubectl -n "$NAMESPACE" rollout status statefulset --timeout=300s \
  postgres-core postgres-inventory postgres-shipping postgres-mailer rabbitmq
echo "waiting for workloads..."
for d in $(kubectl -n "$NAMESPACE" get deploy -o name); do
  kubectl -n "$NAMESPACE" rollout status "$d" --timeout=420s
done
kubectl -n "$NAMESPACE" get pods
