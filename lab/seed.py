#!/usr/bin/env python3
"""Create two disposable crAPI users (A and B) with seeded data, for BOLA and auth testing.

Standard library only. Talks to the local lab (crAPI on :8888, MailHog on :8025) and writes
lab/users.json (git-ignored, mode 600) with credentials and ids. Safe to re-run: existing users are
reused and only missing data is added.

    python3 lab/seed.py [--base http://localhost:8888] [--mail http://localhost:8025]
"""

import argparse
import json
import os
import quopri
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PASSWORD = "Sentry!Test123"  # disposable lab accounts only
USERS = {
    "userA": {"name": "Alice Lab", "email": "alice.lab@example.com", "number": "9876500001"},
    "userB": {"name": "Bob Lab", "email": "bob.lab@example.com", "number": "9876500002"},
}
OUT = Path(__file__).with_name("users.json")


def call(method, url, body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw)
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except ValueError:
            return e.code, raw


def wait_ready(base, seconds=240):
    for _ in range(seconds // 3):
        try:
            if call("GET", f"{base}/health")[0] < 500:
                return
        except OSError:
            pass
        time.sleep(3)
    sys.exit(f"crAPI is not answering at {base}. Start it first: docker compose -f lab/docker-compose.yml up -d")


def login(base, email):
    status, body = call("POST", f"{base}/identity/api/auth/login", {"email": email, "password": PASSWORD})
    return body["token"] if status == 200 and isinstance(body, dict) and body.get("token") else None


def vehicle_mail(mail, email):
    """The welcome mail (in MailHog) carries the VIN and pincode needed to add the user's vehicle."""
    for _ in range(20):
        _, body = call("GET", f"{mail}/api/v2/search?kind=to&query={email}")
        for item in (body.get("items") if isinstance(body, dict) else None) or []:
            raw = item.get("Content", {}).get("Body", "")
            text = re.sub(r"<[^>]+>", " ", quopri.decodestring(raw.encode()).decode("utf-8", "replace"))
            vin = re.search(r"VIN:\s*([A-Z0-9]{17})", text)
            pin = re.search(r"Pincode:\s*(\d{4})", text)
            if vin and pin:
                return vin.group(1), pin.group(1)
        time.sleep(2)
    return None


def seed_user(key, info, base, mail):
    email = info["email"]
    token = login(base, email)
    if token is None:
        status, body = call("POST", f"{base}/identity/api/auth/signup", {**info, "password": PASSWORD})
        if status not in (200, 201):
            sys.exit(f"{key}: sign-up failed ({status}): {body}")
        token = login(base, email)
    if token is None:
        sys.exit(f"{key}: could not log in after sign-up")

    _, vehicles = call("GET", f"{base}/identity/api/v2/vehicle/vehicles", token=token)
    if not (isinstance(vehicles, list) and vehicles):
        creds = vehicle_mail(mail, email)
        if creds:
            status, body = call(
                "POST", f"{base}/identity/api/v2/vehicle/add_vehicle", {"vin": creds[0], "pincode": creds[1]}, token
            )
            if status != 200:
                print(f"  {key}: add_vehicle returned {status}: {body}")
        else:
            print(f"  {key}: no vehicle e-mail found in MailHog; skipping vehicle")
        _, vehicles = call("GET", f"{base}/identity/api/v2/vehicle/vehicles", token=token)
    vehicle = vehicles[0] if isinstance(vehicles, list) and vehicles else None

    status, post = call(
        "POST",
        f"{base}/community/api/v2/community/posts",
        {"title": f"{info['name']}'s private-looking post", "content": f"Seeded by {key} for BOLA testing"},
        token,
    )
    return {
        **info,
        "password": PASSWORD,
        "token": token,
        "vehicle_id": vehicle.get("uuid") if vehicle else None,
        "vehicle_vin": vehicle.get("vin") if vehicle else None,
        "post_id": post.get("id") if status in (200, 201) and isinstance(post, dict) else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8888")
    ap.add_argument("--mail", default="http://localhost:8025")
    args = ap.parse_args()
    wait_ready(args.base)

    result = {}
    for key, info in USERS.items():
        print(f"Seeding {key} ({info['email']})")
        result[key] = seed_user(key, info, args.base, args.mail)
    result["base_url"] = args.base

    OUT.write_text(json.dumps(result, indent=2))
    os.chmod(OUT, 0o600)
    print(f"\nWrote {OUT} (credentials for the two lab users; git-ignored).")
    for key in USERS:
        u = result[key]
        print(f"  {key}: vehicle={u['vehicle_id']} post={u['post_id']}")


if __name__ == "__main__":
    main()
