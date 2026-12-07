"""Pluggable SMS delivery.

Backends:
  console        - no network, marks the message sent (default, safe for demos)
  africastalking - https://africastalking.com
  twilio         - https://twilio.com
"""

import re

import requests
from django.conf import settings
from django.utils import timezone

from .models import SMSMessage


def normalize_phone(raw):
    """Turn 0788..., 788..., 250788... into +250788..."""
    if not raw:
        return ""
    digits = re.sub(r"[^\d+]", "", raw.strip())
    if not digits:
        return ""
    if digits.startswith("+"):
        return digits
    digits = digits.lstrip("0")
    if digits.startswith("250"):
        return "+" + digits
    if len(digits) == 9:
        return "+250" + digits
    return "+" + digits


def _send_africastalking(message):
    if not (settings.AFRICASTALKING_USERNAME and settings.AFRICASTALKING_API_KEY):
        raise RuntimeError("Africa's Talking credentials are not configured")
    payload = {
        "username": settings.AFRICASTALKING_USERNAME,
        "to": message.phone,
        "message": message.body,
    }
    if settings.AFRICASTALKING_SENDER_ID:
        payload["from"] = settings.AFRICASTALKING_SENDER_ID
    response = requests.post(
        "https://api.africastalking.com/version1/messaging",
        headers={
            "apiKey": settings.AFRICASTALKING_API_KEY,
            "Accept": "application/json",
        },
        data=payload,
        timeout=20,
    )
    response.raise_for_status()
    data = response.json()
    recipients = data.get("SMSMessageData", {}).get("Recipients", [])
    if not recipients:
        raise RuntimeError("Africa's Talking returned no recipients")
    status = recipients[0].get("status", "")
    if status.lower() != "success":
        raise RuntimeError(status or "Africa's Talking rejected the message")


def _send_twilio(message):
    if not (settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_FROM_NUMBER):
        raise RuntimeError("Twilio credentials are not configured")
    url = (
        "https://api.twilio.com/2010-04-01/Accounts/"
        f"{settings.TWILIO_ACCOUNT_SID}/Messages.json"
    )
    response = requests.post(
        url,
        auth=(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN),
        data={
            "To": message.phone,
            "From": settings.TWILIO_FROM_NUMBER,
            "Body": message.body,
        },
        timeout=20,
    )
    response.raise_for_status()


def send(message):
    """Deliver one SMSMessage and record the outcome. Returns True on success."""
    backend = (getattr(settings, "SMS_BACKEND", "console") or "console").lower()
    message.provider = backend
    error = ""
    ok = True
    try:
        if backend == "console":
            ok = True
        elif backend == "africastalking":
            _send_africastalking(message)
        elif backend == "twilio":
            _send_twilio(message)
        else:
            raise RuntimeError(f"Unknown SMS_BACKEND: {backend}")
    except Exception as exc:  # noqa: BLE001 - provider errors are reported to the user
        ok = False
        error = str(exc)[:300]

    message.status = SMSMessage.SENT if ok else SMSMessage.FAILED
    message.error = error
    message.sent_at = timezone.now() if ok else None
    message.save(update_fields=["status", "provider", "error", "sent_at"])
    return ok


def queue(village, body, resident=None, phone=""):
    """Create an SMSMessage without sending it."""
    number = normalize_phone(phone or (resident.contact_phone if resident else ""))
    if not number:
        return None
    return SMSMessage.objects.create(
        village=village,
        resident=resident,
        phone=number,
        body=body,
        status=SMSMessage.QUEUED,
    )
