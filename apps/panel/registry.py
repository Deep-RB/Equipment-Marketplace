"""The lists an administrator manages in the panel: what each list shows and
which fields its form has. One set of views (panel.views) serves them all."""
from dataclasses import dataclass, field

from django.db.models import Count, Q
from django.forms import modelform_factory
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import Truncator
from django.utils.translation import gettext_lazy as _

from apps.catalog.models import Category, Industry
from apps.content.models import Faq, Feature, HeroPill, PageBanner, Reason, Step

from apps.core.templatetags.makron import num

from .forms import PanelForm, widget_for


class Number(str):
    """A number shown with Bangla digits on Bangla pages; the list sorts it by its value (td data-order)."""

    def __new__(cls, value):
        text = super().__new__(cls, num(value))
        text.sort = value
        return text


def shown(obj):
    return format_html('<span class="badge {}">{}</span>', "ok" if obj.is_active else "",
                       _("Shown") if obj.is_active else _("Hidden"))


def bangla(*fields):
    """A column saying whether every Bangla field is filled in."""
    def cell(obj):
        done = all(getattr(obj, f"{f}_bn") for f in fields)
        return format_html('<span class="badge {}">{}</span>', "ok" if done else "mid",
                           _("Done") if done else _("Missing"))
    return cell


def text(attr, length=70):
    return lambda obj: Truncator(getattr(obj, attr)).chars(length)


def picture(obj):
    return format_html('<img class="thumb" src="{}" alt="">', obj.image_url)


def icon(obj):
    return format_html('<svg class="icon-preview" viewBox="0 0 64 64" aria-hidden="true"><path d="{}"/></svg>',
                       obj.icon_path)


@dataclass
class Managed:
    key: str
    model: type
    fields: list
    title: str
    add_label: str
    section: str
    columns: list
    can_add: bool = True
    can_delete: bool = True
    queryset: object = None
    form: type = field(init=False)

    def __post_init__(self):
        self.form = modelform_factory(self.model, form=PanelForm, fields=self.fields, formfield_callback=widget_for)

    def objects(self):
        return self.queryset() if self.queryset else self.model.objects.all()

    def back_url(self):
        url = reverse("workspace:admin", args=[self.section])
        return url + f"?tab={self.key}" if self.section == "content" else url

    def rows(self):
        return [(obj, [cell(obj) for _label, cell in self.columns]) for obj in self.objects()]


ORDER = (_("Order"), lambda obj: Number(obj.order))

MANAGED = {m.key: m for m in [
    Managed("industries", Industry, ["name", "name_bn", "icon", "order", "is_active"],
            _("Industries"), _("Add industry"), "categories",
            [(_("Icon"), icon), (_("Name"), lambda o: o.name), (_("Bangla"), lambda o: o.name_bn or "—"),
             (_("Categories"), lambda o: Number(o.n_categories)), (_("Companies"), lambda o: Number(o.n_companies)),
             (_("Machines"), lambda o: Number(o.n_machines)), ORDER,
             (_("Status"), shown)],
            queryset=lambda: Industry.objects.annotate(n_categories=Count("categories", distinct=True),
                                                       n_companies=Count("companies", distinct=True),
                                                       n_machines=Count("categories__machines", distinct=True,
                                                                        filter=Q(categories__machines__is_removed=False)))
            .order_by("order", "name")),
    Managed("categories", Category, ["industry", "name", "name_bn", "order", "is_active"],
            _("Categories"), _("Add category"), "categories",
            [(_("Industry"), lambda o: o.industry.name), (_("Name"), lambda o: o.name),
             (_("Bangla"), lambda o: o.name_bn or "—"), (_("Machines"), lambda o: Number(o.n_machines)), ORDER,
             (_("Status"), shown)],
            queryset=lambda: Category.objects.select_related("industry")
            .annotate(n_machines=Count("machines", filter=Q(machines__is_removed=False)))
            .order_by("industry__order", "industry__name", "order", "name")),
    Managed("pills", HeroPill, ["label", "label_bn", "text", "text_bn", "url", "order", "is_active"],
            _("Hero buttons"), _("Add button"), "content",
            [ORDER, (_("Button text"), text("label")), (_("Sentence"), text("text")), (_("Link"), text("url", 40)),
             (_("Bangla"), bangla("label", "text")), (_("Status"), shown)]),
    Managed("features", Feature, ["eyebrow", "eyebrow_bn", "title", "title_bn", "text", "text_bn", "cta", "cta_bn",
                                  "url", "image", "photo", "order", "is_active"],
            _("Home sections"), _("Add section"), "content",
            [ORDER, (_("Picture"), picture), (_("Title"), text("title")), (_("Link"), text("url", 40)),
             (_("Bangla"), bangla("eyebrow", "title", "text", "cta")), (_("Status"), shown)]),
    Managed("steps", Step, ["title", "title_bn", "text", "text_bn", "order", "is_active"],
            _("How it works"), _("Add step"), "content",
            [ORDER, (_("Title"), text("title")), (_("Text"), text("text")), (_("Bangla"), bangla("title", "text")),
             (_("Status"), shown)]),
    Managed("reasons", Reason, ["title", "title_bn", "text", "text_bn", "order", "is_active"],
            _("Why MAKRON"), _("Add reason"), "content",
            [ORDER, (_("Title"), text("title")), (_("Text"), text("text")), (_("Bangla"), bangla("title", "text")),
             (_("Status"), shown)]),
    Managed("faq", Faq, ["question", "question_bn", "answer", "answer_bn", "order", "is_active"],
            _("FAQ"), _("Add question"), "content",
            [ORDER, (_("Question"), text("question", 90)), (_("Bangla"), bangla("question", "answer")),
             (_("Status"), shown)]),
    Managed("banners", PageBanner, ["headline", "headline_bn", "image", "photo", "tall"],
            _("Page banners"), "", "content",
            [(_("Page"), lambda o: o.get_page_display()), (_("Picture"), picture), (_("Headline"), text("headline")),
             (_("Bangla"), bangla("headline"))],
            can_add=False, can_delete=False),
]}

CONTENT_TABS = ["pills", "features", "steps", "reasons", "faq", "banners"]
