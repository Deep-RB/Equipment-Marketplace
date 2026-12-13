from django.conf import settings
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra):
        if not email:
            raise ValueError("An email address is required")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        """A superuser is also a platform administrator, with a verified email."""
        extra.update(is_staff=True, is_superuser=True, role=User.Role.ADMIN)
        extra.setdefault("email_verified_at", timezone.now())
        return self._create_user(email, password, **extra)


class User(AbstractUser):
    """A person who signs in. Providers and renters act for a company (added in Phase 2)."""

    class Role(models.TextChoices):
        PROVIDER = "provider", _("Equipment Owner / Provider")
        RENTER = "renter", _("SME / Equipment Renter")
        ADMIN = "admin", _("Platform Administrator")

    username = None
    first_name = None
    last_name = None
    email = models.EmailField(_("Email"), unique=True)
    name = models.CharField(_("Your name"), max_length=150)
    phone = models.CharField(_("Phone number"), max_length=20, blank=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.RENTER, db_index=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    # Settings → Notification preferences and Privacy (the prototype's PREFS).
    notify_requests = models.BooleanField(_("Rental request updates"), default=True)
    notify_proposals = models.BooleanField(_("Partnership proposal updates"), default=True)
    notify_verification = models.BooleanField(_("Verification status changes"), default=True)
    notify_messages = models.BooleanField(_("New messages"), default=True)
    show_phone = models.BooleanField(_("Show my phone number to the other party in requests and proposals"),
                                     default=True)
    is_demo = models.BooleanField(
        default=False, help_text="Sample account for the one-tap demo login (only when DEMO_MODE is on).")

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["name"]

    objects = UserManager()

    class Meta:
        ordering = ["-date_joined"]

    def __str__(self):
        return f"{self.name} <{self.email}>"

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower()
        super().save(*args, **kwargs)

    def get_full_name(self):
        return self.name

    def get_short_name(self):
        return self.name.split()[0] if self.name else self.email

    @property
    def is_provider(self):
        return self.role == self.Role.PROVIDER

    @property
    def is_renter(self):
        return self.role == self.Role.RENTER

    @property
    def is_platform_admin(self):
        return self.role == self.Role.ADMIN

    @property
    def email_verified(self):
        return self.email_verified_at is not None

    @property
    def phone_verified(self):
        return bool(self.phone) and self.phone_verified_at is not None

    @property
    def space(self):
        """URL prefix of this user's workspace: owner, sme or admin."""
        return {self.Role.PROVIDER: "owner", self.Role.RENTER: "sme", self.Role.ADMIN: "admin"}[self.role]

    @property
    def home_url(self):
        return reverse(f"workspace:{self.space}", args=["overview"])


class ContactCode(models.Model):
    """A one-time code sent to prove the user owns an email address or phone number."""

    class Channel(models.TextChoices):
        EMAIL = "email", _("Email")
        PHONE = "phone", _("Phone number")

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="contact_codes")
    channel = models.CharField(max_length=5, choices=Channel.choices)
    target = models.CharField(max_length=254, help_text="The address or number the code was sent to.")
    code_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "channel", "-created_at"])]

    def __str__(self):
        return f"{self.channel} code for {self.user_id}"
