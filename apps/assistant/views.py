"""The visitor assistant's endpoint and the administrator's Chat Assistant page
(makron/web/src/chat.tsx and admin.tsx: chat)."""
import json
from urllib.parse import urlencode

from django.db.models import Count, Exists, OuterRef
from django.http import JsonResponse
from django.shortcuts import render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.catalog.models import Category, Industry
from apps.core import ratelimit
from apps.machines.models import Block
from apps.machines.search import base
from apps.rentals.models import Rental

from . import bot
from .models import ChatLog

KEEP = 1000   # questions kept in the log
MESSAGES_PER_MINUTE = 30   # from one address


def listed_machines():
    """Every machine in the marketplace, as the bot reads them."""
    today = timezone.localdate()
    closed = Block.objects.filter(machine=OuterRef("pk"), start__lte=today, end__gte=today)
    booked = Rental.objects.filter(machine=OuterRef("pk"), status__in=Rental.BLOCKING, start__lte=today,
                                   end__gte=today)
    machines = base().annotate(closed=Exists(closed), booked=Exists(booked))
    rows = []
    for m in machines:
        rows.append({"id": m.pk, "name": m.name, "brand": m.brand, "model": m.model_no,
                     "industry": m.category.industry.name, "category": m.category.name,
                     "district": m.company.district, "division": m.company.division, "place": m.place,
                     "per_day": m.day_price, "mode": m.mode, "rating": m.rating,
                     "available_today": m.availability != m.Availability.UNAVAILABLE and not (m.closed or m.booked),
                     "object": m})
    return rows


def _href(target, industries):
    """A link from the bot: a page, or Explore with its filters (our filters take ids)."""
    if "page" in target:
        page = target["page"]
        if page == "register":
            return reverse("accounts:register") + "?role=provider"
        return reverse(f"core:{page}")
    query = {}
    industry = industries.get(target.get("industry"))
    if industry:
        query["industry"] = industry
        if target.get("category"):
            category = Category.objects.filter(industry_id=industry, name=target["category"]).first()
            if category:
                query["category"] = category.pk
    for key in ("location", "max", "mode"):
        if target.get(key):
            query[key] = target[key]
    return reverse("core:explore") + ("?" + urlencode(query) if query else "")


@require_POST
def chat(request):
    """POST {message, context} → the answer as JSON. Anyone may ask; CSRF applies."""
    if ratelimit.hit("chat", ratelimit.client_ip(request), MESSAGES_PER_MINUTE, 60):
        return JsonResponse({"error": _("Too many messages. Please wait a minute and try again.")}, status=429)
    try:
        body = json.loads(request.body or b"{}")
    except ValueError:
        body = {}
    message = str(body.get("message") or "").strip()[:500] if isinstance(body, dict) else ""
    if not message:
        return JsonResponse({"error": _("Type a message")}, status=400)
    industries = dict(Industry.objects.filter(is_active=True).values_list("name", "pk"))   # in menu order
    machines = listed_machines()
    answer = bot.respond(message, translation.get_language(), body.get("context"), machines, list(industries),
                         list(bot.keywords()["places"]))
    found = [m["object"] for m in answer["machines"]]
    ChatLog.objects.create(query=bot.redact(message), lang=answer["lang"], engine=answer["engine"],
                           outcome=answer["outcome"], industry=answer["context"].get("industry", ""),
                           category=answer["context"].get("category", ""), results=len(found))
    oldest = ChatLog.objects.order_by("-created_at", "-pk").values_list("pk", flat=True)[KEEP:KEEP + 1]
    if oldest:
        ChatLog.objects.filter(pk__lte=oldest[0]).delete()
    with translation.override(answer["lang"]):
        html = render_to_string("assistant/_machines.html", {"machines": found}, request) if found else ""
    links = [{"label": link["label"], "href": _href(link["to"], industries)} for link in answer["links"]]
    return JsonResponse({"reply": answer["reply"], "outcome": answer["outcome"], "context": answer["context"],
                         "html": html, "links": links, "options": answer["options"],
                         "explore": answer["outcome"] == "matched" and bool(links)
                         and links[0]["href"].startswith(reverse("core:explore"))})


def _bars(rows, label):
    top = max((n for _, n in rows), default=0)
    return [{"label": label(key), "value": n, "width": round(100 * n / top, 1) if top else 0} for key, n in rows]


def admin_chat(request, ctx):
    """/admin/chat/: how the assistant is used. Questions only; no account is stored."""
    names = {i.name: i.label for i in Industry.objects.all()}
    outcomes = dict(ChatLog.Outcome.choices)
    grouped = lambda field: list(ChatLog.objects.exclude(**{field: ""}).order_by().values_list(field)
                                 .annotate(n=Count("pk")).order_by("-n", field))
    recent = list(ChatLog.objects.all()[:50])
    for row in recent:
        row.sector = names.get(row.industry, row.industry)
    ctx.update(total=ChatLog.objects.count(), recent=recent,
               outcomes=_bars(grouped("outcome"), lambda k: outcomes.get(k, k)),
               sectors=_bars(grouped("industry"), lambda k: names.get(k, k)))
    return render(request, "assistant/admin.html", ctx)
