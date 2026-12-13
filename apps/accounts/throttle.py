"""Slow down password guessing.

After 5 failed logins for one email, or 30 from one IP address, within 15 minutes,
further attempts are refused until the window passes. Counts live in the cache.
"""
from django.core.cache import cache

from apps.core import ratelimit

WINDOW = 15 * 60
PER_ACCOUNT = 5
PER_IP = 30


def _keys(email, ip):
    return f"login-fail:email:{(email or '').strip().lower()}", f"login-fail:ip:{ip or '-'}"


def client_ip(request):
    return ratelimit.client_ip(request)


def is_blocked(email, ip):
    by_email, by_ip = _keys(email, ip)
    return cache.get(by_email, 0) >= PER_ACCOUNT or cache.get(by_ip, 0) >= PER_IP


def record_failure(email, ip):
    for key in _keys(email, ip):
        if not cache.add(key, 1, WINDOW):
            try:
                cache.incr(key)
            except ValueError:  # expired between add and incr
                cache.set(key, 1, WINDOW)


def clear(email):
    cache.delete(_keys(email, "")[0])
