#!/usr/bin/env python3
"""Seeds a sandbox environment with demo merchants, catalogue, stock and orders.

Talks to the platform through the web-console proxy, like the smoke test.
Run it once against an empty environment.

  BASE_URL            web-console origin (default http://localhost:8080)
  ADMIN_EMAIL         staff login
  ADMIN_PASSWORD      staff password
  DEMO_USER_PASSWORD  password given to every demo merchant user
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080").rstrip("/")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@parcelry.example")
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
DEMO_USER_PASSWORD = os.environ["DEMO_USER_PASSWORD"]
CORE = BASE_URL + "/api/core"
INVENTORY = BASE_URL + "/api/inventory"
NOTIFICATIONS = BASE_URL + "/api/notifications"

MERCHANTS = [
    {
        "name": "Halden Outdoor",
        "slug": "halden-outdoor",
        "contact_email": "logistics@halden-outdoor.example",
        "shipping_prefs": {"preferred_carrier": "northwind", "default_service_level": "standard"},
        "users": [("freya.lindqvist", "merchant_admin"), ("jonas.berg", "merchant_user")],
        "products": [
            ("HO-TENT-2P", "Trail tent, 2 person", 18900, 2400, (480, 180, 160), 40, 8),
            ("HO-SLEEP-COMFORT", "Sleeping bag, comfort -5C", 12900, 1650, (420, 240, 240), 60, 10),
            ("HO-STOVE-COMPACT", "Compact gas stove", 4490, 320, (120, 110, 90), 120, 20),
            ("HO-MUG-STEEL", "Insulated steel mug 350 ml", 1890, 240, (95, 95, 120), 300, 40),
            ("HO-HEADLAMP-300", "Headlamp 300 lm", 3490, 95, (80, 60, 50), 14, 12),
            ("HO-PACK-45L", "Trekking backpack 45 l", 15900, 1480, (680, 320, 240), 3, 5),
        ],
    },
    {
        "name": "Brouwerij De Zwaluw",
        "slug": "de-zwaluw",
        "contact_email": "verzending@dezwaluw.example",
        "shipping_prefs": {"preferred_carrier": None, "default_service_level": "standard"},
        "users": [("sanne.dekker", "merchant_admin")],
        "products": [
            ("DZ-TRIPEL-6", "Tripel, 6 x 33 cl", 1740, 3900, (260, 180, 240), 180, 30),
            ("DZ-SAISON-6", "Saison, 6 x 33 cl", 1620, 3900, (260, 180, 240), 150, 30),
            ("DZ-STOUT-4", "Imperial stout, 4 x 33 cl", 1680, 2700, (180, 180, 240), 90, 20),
            ("DZ-GLASS-2", "Tasting glasses, set of 2", 1290, 640, (200, 110, 170), 70, 15),
            ("DZ-GIFTBOX", "Brewery gift box", 3450, 4800, (340, 260, 250), 25, 10),
        ],
    },
    {
        "name": "Atelier Meunier",
        "slug": "atelier-meunier",
        "contact_email": "commandes@atelier-meunier.example",
        "shipping_prefs": {"preferred_carrier": "velo", "default_service_level": "express"},
        "users": [("claire.meunier", "merchant_admin"), ("hugo.roussel", "merchant_user")],
        "products": [
            ("AM-PLANNER-A5", "Weekly planner A5, linen", 2400, 310, (215, 155, 20), 200, 25),
            ("AM-NOTEBOOK-DOT", "Dot grid notebook", 1600, 260, (210, 148, 15), 260, 30),
            ("AM-PEN-BRASS", "Brass fountain pen", 6800, 85, (160, 40, 30), 45, 10),
            ("AM-INK-NOIR", "Bottled ink 50 ml, noir", 1450, 190, (60, 60, 75), 80, 15),
            ("AM-CARDS-12", "Letterpress cards, set of 12", 2200, 230, (160, 115, 30), 110, 20),
        ],
    },
]

ADDRESSES = [
    ("Marit de Vries", None, "Oudegracht 212", "Utrecht", "UT", "3511NR", "NL"),
    ("Lukas Hoffmann", "Hoffmann & Sohn GmbH", "Karl-Liebknecht-Str. 41", "Leipzig", "SN", "04107", "DE"),
    ("Emma Peeters", None, "Mechelsesteenweg 88", "Antwerpen", "VAN", "2018", "BE"),
    ("Camille Laurent", "Librairie du Canal", "14 Quai de Valmy", "Paris", "IDF", "75010", "FR"),
    ("Daan Jansen", "Buitensport Jansen", "Stationsweg 7", "Zwolle", "OV", "8011CZ", "NL"),
    ("Anna Schneider", None, "Lindenallee 23", "Hamburg", "HH", "20259", "DE"),
    ("Pieter Vermeulen", "Café Het Anker", "Vismarkt 3", "Groningen", "GR", "9711KT", "NL"),
    ("Sofie Claes", None, "Brugsestraat 51", "Gent", "VOV", "9000", "BE"),
]

# (merchant index, user index, address index, service level, lines, cancel afterwards)
ORDERS = [
    (0, 0, 0, "standard", [("HO-TENT-2P", 1), ("HO-STOVE-COMPACT", 1)], False),
    (0, 1, 4, "standard", [("HO-MUG-STEEL", 24), ("HO-HEADLAMP-300", 4)], False),
    (0, 0, 1, "express", [("HO-SLEEP-COMFORT", 2)], False),
    (0, 1, 5, "standard", [("HO-STOVE-COMPACT", 6), ("HO-MUG-STEEL", 12)], False),
    (0, 0, 2, "standard", [("HO-PACK-45L", 5)], False),
    (0, 1, 7, "standard", [("HO-HEADLAMP-300", 1)], True),
    (0, 0, 4, "standard", [("HO-TENT-2P", 3), ("HO-SLEEP-COMFORT", 3)], False),
    (1, 0, 6, "standard", [("DZ-TRIPEL-6", 12), ("DZ-SAISON-6", 12)], False),
    (1, 0, 0, "standard", [("DZ-GIFTBOX", 1)], False),
    (1, 0, 2, "standard", [("DZ-STOUT-4", 4), ("DZ-GLASS-2", 2)], False),
    (1, 0, 7, "express", [("DZ-GIFTBOX", 2), ("DZ-GLASS-2", 1)], False),
    (1, 0, 6, "standard", [("DZ-TRIPEL-6", 24)], False),
    (1, 0, 5, "standard", [("DZ-SAISON-6", 2)], True),
    (2, 0, 3, "express", [("AM-PLANNER-A5", 20), ("AM-NOTEBOOK-DOT", 30)], False),
    (2, 1, 0, "standard", [("AM-PEN-BRASS", 1), ("AM-INK-NOIR", 1)], False),
    (2, 0, 5, "express", [("AM-CARDS-12", 3)], False),
    (2, 1, 2, "standard", [("AM-NOTEBOOK-DOT", 2), ("AM-PLANNER-A5", 1)], False),
    (2, 0, 3, "express", [("AM-PEN-BRASS", 6), ("AM-INK-NOIR", 12)], False),
    (2, 1, 7, "standard", [("AM-CARDS-12", 1), ("AM-INK-NOIR", 2)], False),
]


def call(method, url, token=None, body=None, expect=(200, 201)):
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status, payload = resp.status, resp.read()
    except urllib.error.HTTPError as exc:
        status, payload = exc.code, exc.read()
    if status not in expect:
        sys.exit("%s %s -> %s %s" % (method, url, status, payload[:300].decode("utf-8", "replace")))
    return status, (json.loads(payload) if payload else None)


def login(email, password):
    return call("POST", CORE + "/v1/auth/login", body={"email": email, "password": password})[1]["access_token"]


def main():
    staff = login(ADMIN_EMAIL, ADMIN_PASSWORD)
    if call("GET", CORE + "/v1/customers?limit=1", staff)[1]["total"]:
        sys.exit("environment already has customers; refusing to seed twice")

    tokens = []
    for merchant in MERCHANTS:
        _, customer = call(
            "POST",
            CORE + "/v1/customers",
            staff,
            {k: merchant[k] for k in ("name", "slug", "contact_email", "shipping_prefs")},
        )
        merchant["id"] = customer["id"]
        domain = merchant["contact_email"].split("@")[1]
        user_tokens = []
        for local, role in merchant["users"]:
            email = "%s@%s" % (local, domain)
            call(
                "POST",
                CORE + "/v1/users",
                staff,
                {"email": email, "password": DEMO_USER_PASSWORD, "role": role, "customer_id": customer["id"]},
            )
            user_tokens.append(login(email, DEMO_USER_PASSWORD))
        tokens.append(user_tokens)
        for sku, name, price, weight, (length, width, height), _, _ in merchant["products"]:
            call(
                "POST",
                CORE + "/v1/products",
                user_tokens[0],
                {
                    "sku": sku,
                    "name": name,
                    "description": "",
                    "unit_price_cents": price,
                    "currency": "EUR",
                    "weight_grams": weight,
                    "length_mm": length,
                    "width_mm": width,
                    "height_mm": height,
                },
            )
        print("created %s: %d users, %d products" % (merchant["name"], len(merchant["users"]), len(merchant["products"])))

    for index, merchant in enumerate(MERCHANTS):
        last_sku = merchant["products"][-1][0]
        for _ in range(60):
            if call("GET", INVENTORY + "/v1/skus/" + last_sku, tokens[index][0], expect=(200, 404))[0] == 200:
                break
            time.sleep(1)
        else:
            sys.exit("catalogue of %s did not reach inventory" % merchant["name"])
        # roughly two thirds of each SKU in Amsterdam, the rest in Leipzig
        for warehouse, share in (("AMS1", 2), ("LEJ1", 1)):
            lines = []
            for sku, _, _, _, _, quantity, _ in merchant["products"]:
                part = quantity * share // 3 if warehouse == "LEJ1" else quantity - quantity // 3
                if part:
                    lines.append({"sku": sku, "quantity": part})
            call(
                "POST",
                INVENTORY + "/v1/receipts",
                staff,
                {
                    "customer_id": merchant["id"],
                    "warehouse_code": warehouse,
                    "reference": "ASN-%s-%s-2611" % (merchant["slug"][:6].upper(), warehouse),
                    "lines": lines,
                },
            )
        for sku, _, _, _, _, _, reorder_point in merchant["products"]:
            call("PATCH", INVENTORY + "/v1/skus/" + sku, tokens[index][0], {"reorder_point": reorder_point})
        call(
            "PUT",
            NOTIFICATIONS + "/v1/preferences",
            tokens[index][0],
            {"email_enabled": True, "events": {"order.confirmed": index != 1}},
        )
    print("stock received into AMS1 and LEJ1")

    for number, (m, u, a, level, lines, cancel) in enumerate(ORDERS, start=1):
        name, company, line1, city, region, postal_code, country = ADDRESSES[a]
        _, order = call(
            "POST",
            CORE + "/v1/orders",
            tokens[m][u],
            {
                "external_ref": "%s-%05d" % (MERCHANTS[m]["slug"].split("-")[0].upper()[:3], 48210 + number * 7),
                "lines": [{"sku": sku, "quantity": quantity} for sku, quantity in lines],
                "service_level": level,
                "ship_to": {
                    "name": name,
                    "company": company,
                    "line1": line1,
                    "line2": None,
                    "city": city,
                    "region": region,
                    "postal_code": postal_code,
                    "country": country,
                    "phone": None,
                    "email": None,
                },
            },
        )
        print("%s %-10s %s" % (order["order_number"], order["status"], MERCHANTS[m]["name"]))
        if cancel:
            call("POST", CORE + "/v1/orders/%s/cancel" % order["id"], tokens[m][u], {"reason": "customer changed their mind"})
        time.sleep(2)


if __name__ == "__main__":
    main()
