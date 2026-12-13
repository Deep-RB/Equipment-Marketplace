"""Marketplace search: the prototype's filters and sort orders, done in the database."""
from django.db.models import Case, Exists, F, IntegerField, OuterRef, Q, Value, When
from django.db.models.functions import Coalesce

from .forms import to_paisa
from .models import Block, Machine, MachinePhoto

TEXT_FIELDS = ["name", "brand", "model_no", "category__name", "category__name_bn", "category__industry__name",
               "category__industry__name_bn", "company__name", "company__district", "company__division",
               "company__city", "location", "description", "function"]


def base():
    return (Machine.objects.listed().with_day_price().with_rating()
            .select_related("category__industry", "company__user").prefetch_related("photos"))


def search(data, queryset=None):
    """data: cleaned ExploreForm values (missing or invalid ones are skipped)."""
    queryset = base() if queryset is None else queryset
    words = (data.get("q") or "").split()[:8]
    for word in words:
        query = Q()
        for field in TEXT_FIELDS:
            query |= Q(**{f"{field}__icontains": word})
        queryset = queryset.filter(query)
    if data.get("industry"):
        queryset = queryset.filter(category__industry=data["industry"])
    if data.get("category"):
        queryset = queryset.filter(category=data["category"])
    if data.get("location"):
        place = data["location"]
        queryset = queryset.filter(Q(location__icontains=place) | Q(company__district__icontains=place)
                                   | Q(company__division__icontains=place) | Q(company__city__icontains=place))
    for name in ("availability", "condition"):
        if data.get(name):
            queryset = queryset.filter(**{name: data[name]})
    if data.get("access") == "fixed":
        queryset = queryset.filter(fixed_on=True)
    elif data.get("access") == "partner":
        queryset = queryset.filter(partner_on=True)
    if data.get("mode"):
        queryset = queryset.filter(mode__in=[data["mode"], Machine.Mode.BOTH])
    if data.get("min") is not None:
        queryset = queryset.filter(day_price__gte=to_paisa(data["min"]))
    if data.get("max") is not None:
        queryset = queryset.filter(day_price__lte=to_paisa(data["max"]))
    if data.get("capacity") is not None:
        queryset = queryset.filter(capacity__gte=data["capacity"])
    start, end = data.get("start"), data.get("end") or data.get("start")
    if start and end and start <= end:
        busy = Block.objects.filter(machine=OuterRef("pk"), start__lte=end, end__gte=start)
        queryset = queryset.exclude(Exists(busy)).exclude(availability=Machine.Availability.UNAVAILABLE)
    return order(queryset, data.get("sort") or "recommended")


def order(queryset, sort):
    no_price_last = Case(When(day_price__isnull=True, then=Value(1)), default=Value(0), output_field=IntegerField())
    if sort == "low":
        return queryset.order_by(no_price_last, "day_price", "-created_at")
    if sort == "high":
        return queryset.order_by(no_price_last, "-day_price", "-created_at")
    if sort == "recent":
        return queryset.order_by("-created_at", "-pk")
    if sort == "rating":
        return queryset.order_by(F("rating_avg").desc(nulls_last=True), "-review_count", "-created_at", "-pk")
    # Recommended (as in the prototype): available first, then the renters' rating
    # (up to 5 points), a photo, open to both rental and partnership, newest first.
    points = (Case(When(availability="available", then=Value(20)), When(availability="limited", then=Value(10)),
                   default=Value(0), output_field=IntegerField())
              + Case(When(Q(stock_photo__gt="") | Q(has_photo=True), then=Value(2)), default=Value(0),
                     output_field=IntegerField())
              + Case(When(fixed_on=True, partner_on=True, then=Value(1)), default=Value(0),
                     output_field=IntegerField())
              + Coalesce(F("rating_avg"), Value(0.0)))
    return (queryset.alias(has_photo=Exists(MachinePhoto.objects.filter(machine=OuterRef("pk"))))
            .alias(rank=points).order_by("-rank", "-created_at", "-pk"))
