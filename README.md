# infra

Kubernetes manifests and operational scripts for the Parcelry platform.

```
k8s/base            workloads, data stores and shared config (kustomize base)
k8s/overlays/gke    sandbox cluster on GKE
k8s/overlays/staging
k8s/overlays/production
k8s/e2e             order-flow smoke test, run as a Job
scripts/            deploy, secrets, e2e, port-forward, demo data
dev/                docker compose stack for laptops
charts/             Helm chart for shipping
```

## What runs

| workload | image | notes |
|---|---|---|
| `core-api`, `core-worker` | `ghcr.io/parcelry/core-api` | orders, customers, products, auth |
| `inventory`, `inventory-worker` | `ghcr.io/parcelry/inventory` | stock, reservations |
| `shipping-api`, `shipping-worker`, `carrier-sandbox` | `ghcr.io/parcelry/shipping` | labels, tracking |
| `notifications-api`, `notifications-worker` | `ghcr.io/parcelry/notifications` | e-mail and webhooks |
| `web-console` | `ghcr.io/parcelry/web-console` | SPA + reverse proxy to the APIs |
| `postgres-*` | `postgres` | one instance per service |
| `rabbitmq` | `rabbitmq` | `parcelry.events` topic exchange |
| `mailpit` | `axllent/mailpit` | SMTP sink |

Every service migrates its own schema in an init container.

## Deploying

```bash
kubectl config use-context <cluster>
scripts/deploy.sh gke
```

`deploy.sh` creates the namespace, generates `parcelry-secrets` if it does not
exist yet (`scripts/gen-secrets.sh`, random values, never written to disk),
applies the overlay and waits for every rollout.

Image versions are pinned per overlay under `images:`. To roll out a new
version, bump the tag and re-run the deploy.

### GKE sandbox overlay

No Ingress or LoadBalancer; reach the console with a port-forward:

```bash
scripts/port-forward.sh          # http://localhost:8080
scripts/port-forward.sh --all    # + Mailpit :8025, RabbitMQ :15672
```

The data stores use `emptyDir` volumes there. A restarted Postgres pod comes
back empty; restart the owning service's deployments so the init containers
migrate again:

```bash
kubectl -n parcelry rollout restart deploy/core-api deploy/core-worker
```

The staff login is `admin@parcelry.example`; the password is in the secret:

```bash
kubectl -n parcelry get secret parcelry-secrets -o jsonpath='{.data.BOOTSTRAP_ADMIN_PASSWORD}' | base64 -d
```

## Smoke test

```bash
scripts/e2e.sh
```

Runs `k8s/e2e/order_flow.py` as a Job: creates a merchant, a product and
stock, places an order through the console's proxy and waits until the order
is `shipped`, then checks stock, label, tracking, the e-mail and the signed
webhook.

## Demo data

`scripts/seed_demo.py` fills an empty environment with three merchants, their
catalogue, stock in both warehouses and a spread of orders. It refuses to run
when customers already exist.

```bash
scripts/port-forward.sh &
ADMIN_PASSWORD=... DEMO_USER_PASSWORD=... scripts/seed_demo.py
```

On the GKE sandbox the demo users' password is in the `demo-users` secret.

## Local stack

```bash
cp dev/dev.example.env dev/.env
docker compose -f dev/docker-compose.yml --env-file dev/.env up --build
```

## Checks

```bash
pip install -r requirements-dev.txt
make build validate test lint
```
