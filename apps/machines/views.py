"""The provider's machine pages in the /owner/ workspace."""
from datetime import timedelta

from django.contrib import messages
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.companies.views import company_of
from apps.rentals.services import RentalError, close_for_removal
from apps.rentals.services import machine_events as rental_events
from apps.workspace.shell import workspace_view

from . import services
from .forms import BlockForm, MachineForm, MaintenanceForm
from .models import Block, Machine, MaintenanceRecord
from .photos import STOCK, stock_url


def own_machines(user):
    return Machine.objects.filter(company__user=user, is_removed=False)


def _mine(request, pk):
    try:
        pk = int(pk)
    except (TypeError, ValueError):
        raise Http404 from None
    return get_object_or_404(own_machines(request.user).select_related("category__industry", "company__user"), pk=pk)


def provider_stats(company):
    """Numbers and newest listings for the provider's overview."""
    mine = Machine.objects.filter(company=company, is_removed=False) if company else Machine.objects.none()
    return {
        "total": mine.count(),
        "listed": mine.listed().count(),
        "waiting": mine.filter(status=Machine.Status.PENDING).count(),
        "rejected": mine.filter(status=Machine.Status.REJECTED).count(),
        "recent": list(mine.select_related("category__industry", "company").prefetch_related("photos")[:3]),
    }


def calendar_events(machine):
    """Blocked and booked dates for the calendar (FullCalendar: the end date is exclusive)."""
    since = timezone.localdate() - timedelta(days=62)
    blocks = [{"title": str(b.get_reason_display()), "start": b.start.isoformat(),
               "end": (b.end + timedelta(days=1)).isoformat(), "allDay": True, "classNames": [f"ev-{b.reason}"]}
              for b in machine.blocks.filter(end__gte=since)]
    return blocks + rental_events(machine, since)


def record_service(machine, day):
    if not machine.last_service or day > machine.last_service:
        machine.last_service = day
        machine.save(update_fields=["last_service", "updated_at"])


def my_equipment(request, ctx):
    """/owner/equipment/: the provider's listings with quick actions."""
    if request.method == "POST":
        machine = _mine(request, request.POST.get("machine"))
        action = request.POST.get("action")
        try:
            if action == "availability":
                value = request.POST.get("availability")
                if value not in Machine.Availability.values:
                    raise Http404
                machine.availability = value
                machine.save(update_fields=["availability", "updated_at"])
                messages.success(request, _("Availability updated. The marketplace shows the change."))
            elif action in ("publish", "hide"):
                services.publish(machine, action == "publish")
                messages.success(request, _("Listing published.") if action == "publish" else _("Listing hidden."))
            elif action == "remove":
                close_for_removal(machine, request.user)
                services.remove(machine)
                messages.success(request, _("Listing removed."))
            else:
                raise Http404
        except (services.ListingError, RentalError) as e:
            messages.error(request, str(e))
        return redirect("workspace:owner", "equipment")

    machines = (own_machines(request.user).with_day_price()
                .select_related("category__industry", "company__user").prefetch_related("photos"))
    ctx.update(company=company_of(request.user), machines=machines, uses_datatables=True,
               availability_choices=Machine.Availability.choices)
    return render(request, "machines/owner/list.html", ctx)


def add_equipment(request, ctx):
    return _machine_form(request, ctx, None)


@workspace_view("owner", "equipment")
def edit_machine(request, ctx, pk):
    return _machine_form(request, ctx, _mine(request, pk))


def _machine_form(request, ctx, machine):
    company = company_of(request.user)
    if company is None:
        return render(request, "machines/owner/form.html", {**ctx, "no_company": True})
    form = MachineForm(request.POST or None, request.FILES or None, instance=machine, company=company)
    if request.method == "POST" and form.is_valid():
        saved, new = services.save_listing(form, company)
        if not company.is_verified:
            next_step = _("Saved as a hidden draft. It is published after your company is verified.")
        elif saved.status == Machine.Status.PENDING:
            next_step = _("Submitted. An administrator approves it before it appears in the marketplace.")
        elif saved.is_published:
            next_step = _("The listing is in My Equipment and visible in the marketplace.")
        else:
            next_step = _("The listing is hidden. Publish it in My Equipment.")
        messages.success(request, f"{_('Equipment added.') if new else _('Changes saved.')} {next_step}")
        return redirect("machines:detail", saved.pk)
    ctx.update(form=form, machine=machine, company=company, uses_select2=True,
               stock=[(key, value[0], stock_url(key)) for key, value in STOCK.items()])
    return render(request, "machines/owner/form.html", ctx)


@workspace_view("owner", "equipment")
def machine_calendar(request, ctx, pk):
    """Blocked dates and the maintenance log of one machine."""
    machine = _mine(request, pk)
    block_form = BlockForm(prefix="block", machine=machine)
    log_form = MaintenanceForm(prefix="log")
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "block":
            block_form = BlockForm(request.POST, prefix="block", machine=machine)
            if block_form.is_valid():
                block = block_form.save(commit=False)
                block.machine = machine
                block.save()
                messages.success(request, _("Dates blocked."))
                return redirect("machines:calendar", machine.pk)
        elif action == "unblock":
            get_object_or_404(Block, pk=request.POST.get("block") or 0, machine=machine).delete()
            messages.success(request, _("Removed."))
            return redirect("machines:calendar", machine.pk)
        elif action == "log":
            log_form = MaintenanceForm(request.POST, prefix="log")
            if log_form.is_valid():
                record = log_form.save(commit=False)
                record.machine = machine
                record.save()
                record_service(machine, record.date)
                messages.success(request, _("Maintenance recorded."))
                return redirect("machines:calendar", machine.pk)
        elif action == "unlog":
            get_object_or_404(MaintenanceRecord, pk=request.POST.get("record") or 0, machine=machine).delete()
            messages.success(request, _("Removed."))
            return redirect("machines:calendar", machine.pk)
        else:
            raise Http404
    today = timezone.localdate()
    ctx.update(machine=machine, block_form=block_form, log_form=log_form, uses_calendar=True,
               blocks=machine.blocks.filter(end__gte=today), records=machine.maintenance.all(),
               events=calendar_events(machine))
    return render(request, "machines/owner/calendar.html", ctx)


def maintenance_section(request, ctx):
    """/owner/maintenance/: the maintenance log of all the provider's machines."""
    machines = own_machines(request.user)
    form = MaintenanceForm(request.POST if request.method == "POST" and request.POST.get("action") == "log" else None,
                           machines=machines)
    if request.method == "POST":
        if request.POST.get("action") == "unlog":
            get_object_or_404(MaintenanceRecord, pk=request.POST.get("record") or 0, machine__in=machines).delete()
            messages.success(request, _("Removed."))
            return redirect("workspace:owner", "maintenance")
        if form.is_valid():
            record = form.save()
            record_service(record.machine, record.date)
            messages.success(request, _("Maintenance recorded."))
            return redirect("workspace:owner", "maintenance")
    records = MaintenanceRecord.objects.filter(machine__in=machines).select_related("machine")
    ctx.update(form=form, records=records, total=records.aggregate(total=Sum("cost"))["total"] or 0,
               has_machines=machines.exists(), uses_select2=True, uses_datatables=True)
    return render(request, "machines/owner/maintenance.html", ctx)
