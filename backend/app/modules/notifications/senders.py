"""Delivery to email, Slack and signed webhooks."""

import hashlib
import hmac
import json
import smtplib
import time
from email.message import EmailMessage
from urllib.parse import urlsplit

import httpx

from app.core.config import settings
from app.modules.notifications import guard


class SendError(Exception):
    """Delivery failed; the message is safe to store and show (no URLs or secrets)."""


def subject(message: dict) -> str:
    return " ".join(f"[APISentry] {message['headline']}".split())[:200]


def text_body(message: dict) -> str:
    lines = [message["headline"], f"API: {message['api_name']}"]
    for heading, key in (("New findings", "new"), ("Regressed", "regressed")):
        items = message.get(key) or []
        if items:
            lines.append(f"\n{heading}:")
            lines += [f"- [{i['severity']}] {i['title']}" for i in items]
    if message.get("error"):
        lines.append(f"\n{message['error']}")
    return "\n".join(lines)


def _escape_slack(text: str) -> str:
    # Stops text from an imported spec turning into mentions (<!channel>) or links.
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _post(client: httpx.Client, url: str, kind: str, body: bytes, headers: dict[str, str]) -> None:
    try:
        ip = guard.check_url(url, kind=kind)
    except guard.UnsafeUrlError as exc:
        raise SendError(str(exc)) from None
    parts = urlsplit(url)
    host = f"[{ip}]" if ":" in ip else ip
    pinned = parts._replace(netloc=f"{host}:{parts.port}" if parts.port else host).geturl()
    original_host = parts.netloc
    try:
        resp = client.post(
            pinned, content=body, headers={**headers, "Host": original_host, "Content-Type": "application/json"},
            extensions={"sni_hostname": parts.hostname}, follow_redirects=False,
        )  # fmt: skip
    except httpx.HTTPError as exc:
        raise SendError(f"Could not connect ({type(exc).__name__})") from None
    if not 200 <= resp.status_code < 300:
        raise SendError(f"The destination answered HTTP {resp.status_code}")


def send_slack(client: httpx.Client, url: str, message: dict) -> None:
    body = json.dumps({"text": _escape_slack(text_body(message))}).encode()
    _post(client, url, "slack", body, {})


def signature(secret: str, timestamp: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()


def send_webhook(client: httpx.Client, url: str, secret: str, message: dict) -> None:
    body = json.dumps(message, separators=(",", ":"), sort_keys=True).encode()
    ts = str(int(time.time()))
    _post(client, url, "webhook", body, {"X-APISentry-Timestamp": ts, "X-APISentry-Signature": signature(secret, ts, body)})


def send_email(recipients: list[str], message: dict) -> None:
    if not settings.smtp_host:
        raise SendError("Email is not configured on this server (SMTP_HOST is empty)")
    mail = EmailMessage()
    mail["Subject"] = subject(message)
    mail["From"] = settings.smtp_from
    mail["To"] = ", ".join(recipients)
    mail.set_content(text_body(message))
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            if settings.smtp_starttls:
                smtp.starttls()
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(mail)
    except (OSError, smtplib.SMTPException) as exc:
        raise SendError(f"SMTP delivery failed ({type(exc).__name__})") from None
