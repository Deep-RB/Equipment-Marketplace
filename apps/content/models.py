"""Public site content that administrators edit in the MAKRON panel
(/admin/content/ and /admin/platform/). Every text has an English field and
an optional Bangla field (`<name>_bn`); Bangla pages fall back to English."""
from django.core.exceptions import ValidationError
from django.db import models
from django.templatetags.static import static
from django.utils.translation import gettext_lazy as _

# Pictures that ship with the site (static/media/<key>.webp).
BUNDLED_IMAGES = [
    ("dual", _("Two machines")), ("dog", _("Robot on the floor")), ("cnc", _("CNC machine")),
    ("fleet", _("Machine fleet")), ("gantry", _("Gantry crane")), ("rover", _("Rover")),
]
TALL_IMAGES = {"dual", "dog", "cnc"}


def validate_link(value):
    """A page on this site (/explore/) or a full web address."""
    if not value.startswith(("/", "https://", "http://", "mailto:")):
        raise ValidationError(_("Start with / for a page on this site, or with https:// for another site."))


def upload_path(instance, filename):
    import uuid

    ext = filename.rsplit(".", 1)[-1].lower()
    return f"content/{uuid.uuid4().hex}.{ext}"


class Ordered(models.Model):
    order = models.PositiveSmallIntegerField(_("Order"), default=0, help_text=_("Smaller numbers come first."))
    is_active = models.BooleanField(_("Shown on the site"), default=True)

    class Meta:
        abstract = True
        ordering = ["order", "id"]


class Pictured(models.Model):
    image = models.CharField(_("Picture"), max_length=20, choices=BUNDLED_IMAGES, default="dual")
    photo = models.ImageField(_("Or upload a picture"), upload_to=upload_path, blank=True,
                              help_text=_("JPG, PNG or WebP. Replaces the picture chosen above."))

    class Meta:
        abstract = True

    @property
    def image_url(self):
        return self.photo.url if self.photo else static(f"media/{self.image}.webp")


class HeroPill(Ordered):
    label = models.CharField(_("Button text (English)"), max_length=60)
    label_bn = models.CharField(_("Button text (Bangla)"), max_length=60, blank=True)
    text = models.CharField(_("Sentence typed when chosen (English)"), max_length=200)
    text_bn = models.CharField(_("Sentence typed when chosen (Bangla)"), max_length=200, blank=True)
    url = models.CharField(_("Link"), max_length=200, validators=[validate_link])

    class Meta(Ordered.Meta):
        verbose_name = "hero pill"

    def __str__(self):
        return self.label


class Feature(Ordered, Pictured):
    eyebrow = models.CharField(_("Small heading (English)"), max_length=80)
    eyebrow_bn = models.CharField(_("Small heading (Bangla)"), max_length=80, blank=True)
    title = models.CharField(_("Title (English)"), max_length=120)
    title_bn = models.CharField(_("Title (Bangla)"), max_length=120, blank=True)
    text = models.TextField(_("Text (English)"))
    text_bn = models.TextField(_("Text (Bangla)"), blank=True)
    cta = models.CharField(_("Button text (English)"), max_length=60)
    cta_bn = models.CharField(_("Button text (Bangla)"), max_length=60, blank=True)
    url = models.CharField(_("Link"), max_length=200, validators=[validate_link])

    class Meta(Ordered.Meta):
        verbose_name = "home feature"

    def __str__(self):
        return self.title


class Step(Ordered):
    title = models.CharField(_("Title (English)"), max_length=120)
    title_bn = models.CharField(_("Title (Bangla)"), max_length=120, blank=True)
    text = models.TextField(_("Text (English)"))
    text_bn = models.TextField(_("Text (Bangla)"), blank=True)

    class Meta(Ordered.Meta):
        verbose_name = "how-it-works step"

    def __str__(self):
        return self.title


class Reason(Ordered):
    """The "Why MAKRON" cards on the home and About pages."""

    title = models.CharField(_("Title (English)"), max_length=120)
    title_bn = models.CharField(_("Title (Bangla)"), max_length=120, blank=True)
    text = models.TextField(_("Text (English)"))
    text_bn = models.TextField(_("Text (Bangla)"), blank=True)

    class Meta(Ordered.Meta):
        verbose_name = "reason"

    def __str__(self):
        return self.title


class Faq(Ordered):
    question = models.CharField(_("Question (English)"), max_length=200)
    question_bn = models.CharField(_("Question (Bangla)"), max_length=200, blank=True)
    answer = models.TextField(_("Answer (English)"))
    answer_bn = models.TextField(_("Answer (Bangla)"), blank=True)

    class Meta(Ordered.Meta):
        verbose_name = "FAQ entry"
        verbose_name_plural = "FAQ"

    def __str__(self):
        return self.question


class PageBanner(Pictured):
    """The picture and headline under the top bar of a public page."""

    class Page(models.TextChoices):
        EXPLORE = "explore", _("Explore Machines")
        INDUSTRIES = "industries", _("Industries")
        HOW = "how", _("How It Works")
        ABOUT = "about", _("About")
        CONTACT = "contact", _("Contact")
        LOGIN = "login", _("Login")
        REGISTER = "register", _("Create account")

    page = models.CharField(_("Page"), max_length=20, choices=Page.choices, unique=True)
    headline = models.CharField(_("Headline (English)"), max_length=120)
    headline_bn = models.CharField(_("Headline (Bangla)"), max_length=120, blank=True)
    tall = models.BooleanField(_("Tall picture"), default=False,
                               help_text=_("Show more of the picture's height."))

    class Meta:
        ordering = ["page"]

    def __str__(self):
        return self.get_page_display()


DEFAULT_CANCELLATION_POLICY = ("Cancellation requests are reviewed against the terms agreed by both parties. "
                               "No refund is automatic or guaranteed.")
DEFAULT_CANCELLATION_POLICY_BN = ("বাতিলের অনুরোধ দুই পক্ষের সম্মত শর্ত অনুযায়ী পর্যালোচনা করা হয়। "
                                  "কোনো ফেরত স্বয়ংক্রিয় বা নিশ্চিত নয়।")


class SiteSettings(models.Model):
    """One row: the prototype's platform settings (approval, cancellation
    policy, contact email) plus contact details and site-wide text."""

    contact_email = models.EmailField(_("Contact email"), blank=True,
                                      help_text=_("Shown on the site. Empty: the CONTACT_EMAIL setting is used."))
    contact_phone = models.CharField(_("Support phone"), max_length=30, blank=True)
    address = models.CharField(_("Office address (English)"), max_length=255, blank=True)
    address_bn = models.CharField(_("Office address (Bangla)"), max_length=255, blank=True)
    office_hours = models.CharField(_("Office hours (English)"), max_length=120, blank=True)
    office_hours_bn = models.CharField(_("Office hours (Bangla)"), max_length=120, blank=True)
    home_intro = models.CharField(_("Home page sentence (English)"), max_length=200, blank=True,
                                  help_text=_("Typed out under the home page headline."))
    home_intro_bn = models.CharField(_("Home page sentence (Bangla)"), max_length=200, blank=True)
    footer_text = models.TextField(_("Footer text (English)"), blank=True)
    footer_text_bn = models.TextField(_("Footer text (Bangla)"), blank=True)
    facebook_url = models.URLField(_("Facebook page"), blank=True)
    linkedin_url = models.URLField(_("LinkedIn page"), blank=True)
    youtube_url = models.URLField(_("YouTube channel"), blank=True)
    machines_need_approval = models.BooleanField(
        _("New listings need admin approval"), default=True,
        help_text=_("When off, a verified provider's new listing appears in the marketplace at once."))
    cancellation_policy = models.TextField(_("Cancellation Policy"), default=DEFAULT_CANCELLATION_POLICY,
                                           help_text=_("Shown with rental requests and agreements."))
    cancellation_policy_bn = models.TextField(_("Cancellation Policy (Bangla)"), blank=True,
                                              default=DEFAULT_CANCELLATION_POLICY_BN)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "site settings"
        verbose_name_plural = "site settings"

    def __str__(self):
        return "Site settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def socials(self):
        return [(name, url) for name, url in (("Facebook", self.facebook_url), ("LinkedIn", self.linkedin_url),
                                              ("YouTube", self.youtube_url)) if url]
