#!/usr/bin/env python3
"""End-to-end smoke test: place an order and watch it ship.

Talks to the platform only through the web-console reverse proxy, the same
way a browser does. Standard library only so it can run in a bare python image.

  BASE_URL            web-console origin              (default http://web-console)
  ADMIN_EMAIL         staff login
  ADMIN_PASSWORD      staff password
  MAILPIT_URL         optional; verifies the "shipped" e-mail when set
  WEBHOOK_HOST        optional; address the cluster can reach this process on.
                      When set a webhook subscription is registered and the
                      signed delivery is verified.
  WEBHOOK_PORT        (default 9099)
  SHIP_TIMEOUT        seconds to wait for `shipped`   (default 180)
  WAIT_DELIVERED      "1" to also wait for `delivered`
"""
import hashlib
import hmac
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE_URL = os.environ.get("BASE_URL", "http://web-console").rstrip("/")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@parcelry.example")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
MAILPIT_URL = os.environ.get("MAILPIT_URL", "").rstrip("/")
WEBHOOK_HOST = os.environ.get("WEBHOOK_HOST", "")
WEBHOOK_PORT = int(os.environ.get("WEBHOOK_PORT", "9099"))
SHIP_TIMEOUT = int(os.environ.get("SHIP_TIMEOUT", "180"))
WAIT_DELIVERED = os.environ.get("WAIT_DELIVERED", "") == "1"

CORE = BASE_URL + "/api/core"
INVENTORY = BASE_URL + "/api/inventory"
SHIPPING = BASE_URL + "/api/shipping"
NOTIFICATIONS = BASE_URL + "/api/notifications"


class StepFailed(Exception):
    pass


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def call(method, url, token=None, body=None, headers=None, expect=(200, 201), raw=False):
    data = None
    hdrs = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    if token:
        hdrs["Authorization"] = "Bearer " + token
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status, payload = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, payload = exc.code, exc.read()
    if expect and status not in expect:
        raise StepFailed("%s %s -> %s %s" % (method, url, status, payload[:400].decode("utf-8", "replace")))
    if raw:
        return status, payload.decode("utf-8", "replace")
    try:
        return status, json.loads(payload) if payload else None
    except ValueError:
        return status, payload.decode("utf-8", "replace")


def wait_for(what, fn, timeout, interval=2.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        try:
            last = fn()
            if last:
                return last
        except StepFailed as exc:
            last = exc
        time.sleep(interval)
    raise StepFailed("timed out after %ss waiting for %s (last: %r)" % (timeout, what, last))


def sign(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


class WebhookSink:
    """Tiny receiver for signed webhook deliveries."""

    def __init__(self, port):
        self.received = []
        sink = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                sink.received.append(
                    {
                        "event": self.headers.get("X-Parcelry-Event"),
                        "signature": self.headers.get("X-Parcelry-Signature"),
                        "body": body,
                    }
                )
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def find(self, event_type, order_id):
        for item in self.received:
            if item["event"] != event_type:
                continue
            try:
                data = json.loads(item["body"]).get("data") or {}
            except ValueError:
                continue
            if data.get("order_id") == order_id:
                return item
        return None


def login(email, password):
    _, body = call("POST", CORE + "/v1/auth/login", body={"email": email, "password": password})
    return body["access_token"]


def main():
    run = uuid.uuid4().hex[:8]
    sku = "E2E-%s" % run.upper()
    log("run %s against %s" % (run, BASE_URL))

    call("GET", BASE_URL + "/healthz", expect=(200,), raw=True)
    staff = login(ADMIN_EMAIL, ADMIN_PASSWORD)
    log("logged in as staff")

    _, customer = call(
        "POST",
        CORE + "/v1/customers",
        staff,
        {"name": "E2E Merchant %s" % run, "slug": "e2e-%s" % run, "contact_email": "ops+%s@merchant.example" % run},
    )
    customer_id = customer["id"]
    merchant_email = "buyer+%s@merchant.example" % run
    merchant_password = uuid.uuid4().hex
    call(
        "POST",
        CORE + "/v1/users",
        staff,
        {"email": merchant_email, "password": merchant_password, "role": "merchant_admin", "customer_id": customer_id},
    )
    merchant = login(merchant_email, merchant_password)
    log("customer %s and merchant user created" % customer_id)

    call(
        "POST",
        CORE + "/v1/products",
        merchant,
        {
            "sku": sku,
            "name": "E2E widget %s" % run,
            "description": "created by the e2e run",
            "unit_price_cents": 1250,
            "currency": "EUR",
            "weight_grams": 400,
            "length_mm": 200,
            "width_mm": 120,
            "height_mm": 60,
        },
    )
    wait_for(
        "sku %s to reach inventory" % sku,
        lambda: call("GET", INVENTORY + "/v1/skus/" + sku, merchant, expect=(200, 404))[0] == 200,
        60,
    )
    log("product %s propagated to inventory" % sku)

    call(
        "POST",
        INVENTORY + "/v1/receipts",
        staff,
        {
            "customer_id": customer_id,
            "warehouse_code": "AMS1",
            "reference": "E2E-RCPT-%s" % run,
            "lines": [{"sku": sku, "quantity": 10}],
        },
    )
    log("received 10 units into AMS1")

    sink = None
    secret = None
    if WEBHOOK_HOST:
        sink = WebhookSink(WEBHOOK_PORT)
        _, sub = call(
            "POST",
            NOTIFICATIONS + "/v1/webhooks",
            merchant,
            {"url": "http://%s:%d/hook" % (WEBHOOK_HOST, WEBHOOK_PORT), "event_types": ["*"]},
        )
        secret = sub["secret"]
        log("webhook subscription %s registered" % sub["id"])

    ship_to = {
        "name": "Jo Tester",
        "company": "Testbedrijf BV",
        "line1": "Teststraat 1",
        "line2": None,
        "city": "Utrecht",
        "region": "UT",
        "postal_code": "3511AA",
        "country": "NL",
        "phone": None,
        "email": "jo.tester+%s@shopper.example" % run,
    }
    lines = [{"sku": sku, "quantity": 2}]
    _, quote = call("POST", CORE + "/v1/orders/quote", merchant, {"lines": lines, "ship_to": ship_to})
    log("quote: subtotal=%s shipping=%s total=%s" % (quote.get("subtotal_cents"), quote.get("shipping_cents"), quote.get("total_cents")))

    idem = str(uuid.uuid4())
    payload = {"external_ref": "E2E-%s" % run, "lines": lines, "ship_to": ship_to, "service_level": "standard"}
    status, order = call("POST", CORE + "/v1/orders", merchant, payload, headers={"Idempotency-Key": idem})
    order_id = order["id"]
    log("order %s placed (%s), status=%s" % (order["order_number"], order_id, order["status"]))
    if status != 201:
        raise StepFailed("expected 201 on first POST /v1/orders, got %s" % status)
    if order["status"] != "confirmed":
        raise StepFailed("expected order to be confirmed, got %s" % order["status"])
    status, again = call("POST", CORE + "/v1/orders", merchant, payload, headers={"Idempotency-Key": idem})
    if again["id"] != order_id or status != 200:
        raise StepFailed("idempotent replay returned %s / %s" % (status, again["id"]))

    seen = []

    def shipped():
        _, cur = call("GET", CORE + "/v1/orders/" + order_id, merchant)
        if not seen or seen[-1] != cur["status"]:
            seen.append(cur["status"])
            log("order status -> %s" % cur["status"])
        return cur if cur["status"] in ("shipped", "delivered") else None

    order = wait_for("order to ship", shipped, SHIP_TIMEOUT)
    if not order.get("tracking_number"):
        raise StepFailed("shipped order has no tracking number")

    _, detail = call("GET", CORE + "/v1/orders/%s?expand=shipments" % order_id, merchant)
    shipments = detail.get("shipments") or []
    if len(shipments) != 1:
        raise StepFailed("expected one shipment on the order, got %r" % (detail.get("shipments_error") or shipments))
    shipment_id = shipments[0]["id"]
    _, label = call("GET", SHIPPING + "/v1/shipments/%s/label" % shipment_id, merchant, raw=True)
    if "^XA" not in label:
        raise StepFailed("label does not look like ZPL")
    _, tracking = call("GET", SHIPPING + "/v1/shipments/%s/tracking" % shipment_id, merchant)
    log("shipment %s via %s, tracking %s, %d tracking events" % (shipment_id, shipments[0]["carrier"], order["tracking_number"], len(tracking["items"])))

    _, timeline = call("GET", CORE + "/v1/orders/%s/events" % order_id, merchant)
    log("timeline: " + " > ".join(item["type"] for item in timeline["items"]))

    def stock_committed():
        _, stock = call("GET", INVENTORY + "/v1/stock?sku=" + sku, merchant)
        row = [i for i in stock["items"] if i["warehouse_code"] == "AMS1"]
        return row[0] if row and row[0]["on_hand"] == 8 and row[0]["reserved"] == 0 else None

    wait_for("stock to show the committed reservation", stock_committed, 30)
    log("stock after shipment: on_hand=8 reserved=0")

    if MAILPIT_URL:
        def mail_arrived():
            _, res = call("GET", MAILPIT_URL + "/api/v1/search?query=" + order["order_number"])
            return [
                m
                for m in res.get("messages", [])
                if "shipped" in (m.get("Subject", "") + " " + m.get("Snippet", "")).lower()
            ]

        mails = wait_for("the shipped e-mail", mail_arrived, 60)
        log("e-mail delivered: %r" % mails[0]["Subject"])

    if sink:
        hit = wait_for("the shipment.shipped webhook", lambda: sink.find("shipment.shipped", order_id), 60)
        if not hmac.compare_digest(hit["signature"] or "", sign(secret, hit["body"])):
            raise StepFailed("webhook signature mismatch")
        log("webhook shipment.shipped received with a valid signature")

    if WAIT_DELIVERED:
        def delivered():
            _, cur = call("GET", CORE + "/v1/orders/" + order_id, merchant)
            return cur["status"] == "delivered"

        wait_for("order to be delivered", delivered, 300, 5)
        log("order delivered")

    log("PASS: order %s shipped" % order["order_number"])


if __name__ == "__main__":
    try:
        main()
    except StepFailed as exc:
        log("FAIL: %s" % exc)
        sys.exit(1)
