"""Administrators: the machine listings list and the approve / reject decision."""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.companies.review import _badge, _datatable, _day
from apps.core.templatetags.makron import money
from apps.workspace.shell import workspace_view

from . import services
from .models import Machine


def admin_stats():
    """Listing numbers for the administrator's overview."""
    live = Machine.objects.filter(is_removed=False)
    numbers = live.aggregate(total=Count("id"), waiting=Count("id", filter=Q(status=Machine.Status.PENDING)))
    numbers["listed"] = Machine.objects.listed().count()
    return numbers


def machines_section(request, ctx):
    """/admin/machines/"""
    counts = dict(Machine.objects.filter(is_removed=False).values_list("status").annotate(n=Count("id")))
    ctx.update(statuses=[(value, label, counts.get(value, 0)) for value, label in Machine.Status.choices],
               need_approval=services.needs_approval(), uses_datatables=True, uses_select2=True)
    return render(request, "machines/admin_list.html", ctx)


@workspace_view("admin", "machines")
@require_GET
def machines_data(request, ctx):
    queryset = (Machine.objects.filter(is_removed=False).with_day_price()
                .select_related("company__user", "category__industry"))
    if request.GET.get("status") in Machine.Status.values:
        queryset = queryset.filter(status=request.GET["status"])

    def row(m):
        url = reverse("machines:detail", args=[m.pk])
        state, badge = m.listing_state
        company = m.company
        return {
            "machine": format_html('<a href="{}"><b>{}</b></a><br><small class="muted">{}<br>{} {}</small>',
                                   url, m.name, m.code, m.brand, m.model_no),
            "provider": format_html('<a href="{}">{}</a><br>{}', reverse("companies:detail", args=[company.pk]),
                                    company.name, _badge(company.get_status_display(), company.badge)),
            "category": format_html("{}<br><small class=\"muted\">{}</small>", m.category.label, m.industry.label),
            "price": money(m.day_price) + " / " + _("day") if m.day_price else _("Partnership only"),
            "created": _day(m.created_at),
            "status": _badge(state, badge),
            "open": format_html('<a class="btn ghost sm" href="{}">{}</a>', url, _("Open")),
        }

    return _datatable(request, queryset,
                      {"machine": "name", "provider": "company__name", "category": "category__name",
                       "price": "day_price", "created": "created_at", "status": "status"},
                      ["name", "brand", "model_no", "company__name", "category__name", "location"], row)


@workspace_view("admin", "machines")
@require_POST
def decide(request, ctx, pk):
    machine = get_object_or_404(Machine, pk=pk)
    approve = request.POST.get("action") == "approve"
    try:
        machine = services.decide(machine, approve, request.POST.get("note", ""))
    except services.ListingError as e:
        messages.error(request, str(e))
    else:
        messages.success(request, _("Listing approved.") if approve else _("Listing rejected."))
        services.notify(request, machine)
    return redirect("machines:detail", machine.pk)
