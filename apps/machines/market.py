"""The public marketplace: Explore, the machine page, and renters' saved machines."""
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.core.views import banner_for
from apps.workspace.shell import wrong_role

from .forms import ExploreForm
from .models import Machine, SavedMachine
from .search import base, order, search
from .views import calendar_events

PER_PAGE = 12


def saved_ids(user):
    if user.is_authenticated and user.is_renter:
        return set(SavedMachine.objects.filter(user=user).values_list("machine_id", flat=True))
    return set()


def suggested(company, limit=3):
    """A few listed machines for a renter's overview, from their own industry first."""
    ranked = order(base(), "recommended")
    if company and company.industry_id:
        same = list(ranked.filter(category__industry=company.industry_id)[:limit])
        if len(same) >= limit:
            return same
        return same + list(ranked.exclude(pk__in=[m.pk for m in same])[:limit - len(same)])
    return list(ranked[:limit])


def home_machines(limit=6):
    """Listed machines for the home page."""
    return list(order(base(), "recommended")[:limit])


def results(request):
    """Filter form, one page of results, and the query string for page links."""
    form = ExploreForm(request.GET or None)
    data = {}
    if form.is_bound:
        form.is_valid()  # runs the checks; a filter with a wrong value is left out
        data = form.cleaned_data
    page = Paginator(search(data), PER_PAGE).get_page(request.GET.get("page"))
    query = urlencode([(k, v) for k, v in request.GET.items() if k != "page" and v])
    return {"form": form, "page": page, "query": query, "saved_ids": saved_ids(request.user)}


def explore(request):
    ctx = results(request)
    ctx["banner"] = banner_for("explore")
    return render(request, "machines/explore.html", ctx)


def explore_section(request, ctx):
    """/sme/explore/: the same search inside the renter's workspace."""
    ctx.update(results(request))
    return render(request, "machines/explore_workspace.html", ctx)


def saved_section(request, ctx):
    """/sme/saved/: machines the renter saved that are still in the marketplace."""
    machines = base().filter(saved_by__user=request.user).order_by("-saved_by__created_at")
    hidden = SavedMachine.objects.filter(user=request.user).count() - len(machines)
    ctx.update(machines=machines, hidden=hidden, saved_ids={m.pk for m in machines})
    return render(request, "machines/saved.html", ctx)


def machine_detail(request, pk):
    machine = get_object_or_404(Machine.objects.select_related("category__industry", "company__user")
                                .prefetch_related("photos"), pk=pk)
    user = request.user
    admin = user.is_authenticated and user.is_platform_admin
    owner = user.is_authenticated and machine.company.user_id == user.pk
    if not (admin or (owner and not machine.is_removed) or machine.is_listed):
        raise Http404
    more = (Machine.objects.listed().with_day_price().filter(company=machine.company).exclude(pk=machine.pk)
            .select_related("category__industry", "company__user").prefetch_related("photos")[:3])
    saved = saved_ids(user)
    ctx = {"machine": machine, "owner": owner, "admin": admin, "more": more, "uses_calendar": True,
           "events": calendar_events(machine), "records": machine.maintenance.all()[:10],
           "saved": machine.pk in saved, "saved_ids": saved,
           "renter": user.is_authenticated and user.is_renter}
    return render(request, "machines/detail.html", ctx)


@login_required
@require_POST
def toggle_saved(request, pk):
    if not request.user.is_renter:
        return wrong_role(request)
    machine = get_object_or_404(Machine.objects.listed(), pk=pk)
    deleted, _rows = SavedMachine.objects.filter(user=request.user, machine=machine).delete()
    if deleted:
        messages.success(request, _("Removed from Saved."))
    else:
        SavedMachine.objects.create(user=request.user, machine=machine)
        messages.success(request, _("Saved. Find it under Saved Equipment."))
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(target)
    return redirect(machine)
