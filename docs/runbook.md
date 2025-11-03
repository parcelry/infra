# Runbook

## An order is stuck in `confirmed`

1. `kubectl -n parcelry logs deploy/core-worker | grep outbox` - is the outbox draining?
2. RabbitMQ UI (`scripts/port-forward.sh --all`, :15672): look at `shipping.events` and its
   `.dead` queue.
3. `kubectl -n parcelry logs deploy/shipping-worker` - label purchase errors show up as
   retries; after five attempts the shipment goes to `exception`.

## An order is stuck in `fulfilling`

The carrier has not reported a pickup yet, or `reservation.committed` never arrived.
Check `inventory.events` / `inventory.events.dead` and the inventory-worker log.

## Dead-letter queues

Every consumer queue has a `<queue>.dead` sibling. Messages land there after five failed
deliveries. Re-publish from the management UI after fixing the cause; consumers are
idempotent on the event id.

## Mail is not arriving

Check `GET /v1/deliveries?status=failed` on the notifications API. The worker retries with
backoff. The mailer queue is still called `mailer.events`.

## Rotating secrets

`scripts/gen-secrets.sh --rotate` replaces every value, including database passwords.
Only do this on environments with disposable data, then restart everything.
