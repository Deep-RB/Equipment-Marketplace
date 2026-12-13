"""Counting requests in the shared cache, to slow down abuse of forms that send email or do work.

`hit(scope, key, limit, window)` counts one request and says whether the limit is now passed.
Counts live in the cache (settings.CACHES), so every web worker sees the same numbers."""
from django.conf import settings
from django.core.cache import cache


def client_ip(request):
    """The visitor's address. Behind settings.TRUSTED_PROXIES reverse proxies it is read from
    X-Forwarded-For, counting proxies from the right, so a visitor cannot pick their own address."""
    proxies = getattr(settings, "TRUSTED_PROXIES", 0)
    if proxies:
        forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
        if len(forwarded) >= proxies:
            return forwarded[-proxies]
    return request.META.get("REMOTE_ADDR", "")


def _key(scope, key):
    return f"rate:{scope}:{(key or '-').strip().lower()}"


def count(scope, key):
    return cache.get(_key(scope, key), 0)


def hit(scope, key, limit, window):
    """Count one request; True when this one goes over `limit` within `window` seconds."""
    name = _key(scope, key)
    if cache.add(name, 1, window):
        return limit < 1
    try:
        value = cache.incr(name)
    except ValueError:      # expired between add and incr
        cache.set(name, 1, window)
        value = 1
    return value > limit
