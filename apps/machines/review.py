"""Administrators: the machine listings list and the approve / reject decision."""
from django.contrib import messages
from django.db.models import Case, IntegerField, Value, When
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.companies.review import _badge, _datatable
from apps.workspace.shell import workspace_view

from . import services
from .models import Machine


def machines_section(request, ctx):
    """/admin/machines/: as in the prototype, every listing with Approve and Reject."""
    ctx.update(uses_datatables=True)
    return render(request, "machines/admin_list.html", ctx)


@workspace_view("admin", "machines")
@require_GET
def machines_data(request, ctx):
    # Waiting listings first (the status column sorts pending, approved, rejected).
    queryset = (Machine.objects.filter(is_removed=False)
                .select_related("company__user", "category__industry")
                .annotate(status_rank=Case(When(status=Machine.Status.PENDING, then=Value(0)),
                                           When(status=Machine.Status.APPROVED, then=Value(1)),
                                           default=Value(2), output_field=IntegerField())))
    token = get_token(request)
    back = reverse("workspace:admin", args=["machines"])

    def row(m):
        company = m.company
        approve = format_html(
            '<form method="post" action="{}"><input type="hidden" name="csrfmiddlewaretoken" value="{}">'
            '<input type="hidden" name="next" value="{}"><input type="hidden" name="action" value="approve">'
            '<button class="btn ghost sm"{}>{}</button></form>',
            reverse("machines:decide", args=[m.pk]), token, back,
            " disabled" if m.status == Machine.Status.APPROVED else "", _("Approve"))
        reject = format_html(
            '<button type="button" class="btn ghost sm" data-dialog="machine-reject" data-url="{}" data-name="{}"{}>{}</button>',
            reverse("machines:decide", args=[m.pk]), m.name,
            " disabled" if m.status == Machine.Status.REJECTED else "", _("Reject"))
        verified = (format_html('<span class="verified">✓ {}</span>', _("Verified")) if company.is_verified
                    else _badge(company.get_status_display(), company.badge))
        return {
            "machine": format_html('<a href="{}">{}</a>', reverse("machines:detail", args=[m.pk]), m.name),
            "provider": format_html("{}<br>{}", company.name, verified),
            "industry": m.industry.label,
            "status": _badge(m.get_status_display(), STATUS_BADGE[m.status]),
            "actions": format_html('<div class="row">{}{}</div>', approve, reject),
        }

    return _datatable(request, queryset,
                      {"machine": "name", "provider": "company__name", "industry": "category__industry__name",
                       "status": "status_rank"},
                      ["name", "brand", "model_no", "company__name", "category__name", "location"], row)


STATUS_BADGE = {Machine.Status.PENDING: "mid", Machine.Status.APPROVED: "ok", Machine.Status.REJECTED: "bad"}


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
    back = request.POST.get("next", "")
    if back.startswith("/admin/") and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
        return redirect(back)
    return redirect("machines:detail", machine.pk)
