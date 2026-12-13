import re

from django.core import mail

from apps.accounts.models import User

PASSWORD = "Strong-pass-2026"


def make_user(role=User.Role.PROVIDER, email=None, **extra):
    email = email or f"{role}@example.com"
    extra.setdefault("name", f"Test {role.title()}")
    extra.setdefault("phone", "01712345678")
    return User.objects.create_user(email=email, password=PASSWORD, role=role, **extra)


def last_code():
    """The 6-digit code in the most recent email."""
    return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)
