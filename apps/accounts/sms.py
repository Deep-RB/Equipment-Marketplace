"""Sending text messages.

No SMS gateway is chosen yet. settings.SMS_BACKEND picks how messages go out:
  ""         phone verification is switched off (the default outside DEBUG)
  "console"  the message is written to the server log (development)
A real Bangladesh gateway gets its own backend here once one is chosen.
"""
import logging

from django.conf import settings

log = logging.getLogger("makron.sms")


class SMSUnavailable(Exception):
    pass


def sms_enabled():
    return bool(getattr(settings, "SMS_BACKEND", ""))


def send_sms(phone, text):
    backend = getattr(settings, "SMS_BACKEND", "")
    if backend == "console":
        log.warning("SMS to %s: %s", phone, text)
        return
    raise SMSUnavailable("No SMS gateway is configured")
