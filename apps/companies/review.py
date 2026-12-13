"""The administrator's side: verification queues, the review page, the lists of
all companies and all users (DataTables, server-side)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.html import format_html
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.accounts.models import User
from apps.core.templatetags.makron import num
from apps.workspace.shell import context_for, workspace_view, wrong_role

from . import services
from .forms import DocumentForm
from .models import CHECKS, Company, Document

S = Company.Status
BUCKETS = {
    "pending": (S.PENDING, S.UNDER_REVIEW, S.INFO_REQUESTED),
    "approved": (S.VERIFIED,),
    "other": (S.UNVERIFIED, S.REJECTED),
}


def _day(value):
    return num(date_format(timezone.localtime(value), "j M Y")) if value else "—"


def _badge(label, kind):
    return format_html('<span class="badge {}">{}</span>', kind, label)


# ---------- pages ----------

def overview_data():
    """Numbers and recent activity for the administrator's overview."""
    from .models import Event

    by = Company.objects.values("user__role").annotate(
        total=Count("id"),
        waiting=Count("id", filter=Q(status__in=(S.PENDING, S.UNDER_REVIEW))),
        approved=Count("id", filter=Q(status=S.VERIFIED)),
    )
    stats = {row["user__role"]: row for row in by}
    empty = {"total": 0, "waiting": 0, "approved": 0}
    return {
        "company_stats": {"provider": stats.get("provider", empty), "renter": stats.get("renter", empty)},
        "activity": Event.objects.select_related("company__user", "actor").exclude(status=S.UNVERIFIED)
        .order_by("-at", "-id")[:10],
    }


def queue(role):
    """/admin/providers/ and /admin/renters/: applications by state."""
    def view(request, ctx):
        tab = request.GET.get("tab") if request.GET.get("tab") in BUCKETS else "pending"
        rows = Company.objects.filter(user__role=role).values("status").annotate(n=Count("id"))
        by_status = {r["status"]: r["n"] for r in rows}
        counts = {key: sum(by_status.get(s, 0) for s in statuses) for key, statuses in BUCKETS.items()}
        ctx.update(role=role, tab=tab, counts=counts, uses_datatables=True,
                   source=f"{reverse('companies:data')}?role={role}&bucket={tab}")
        return render(request, "companies/queue.html", ctx)
    return view


provider_queue = queue(User.Role.PROVIDER)
renter_queue = queue(User.Role.RENTER)


def all_companies(request, ctx):
    rows = Company.objects.values("status").annotate(n=Count("id"))
    by_status = {r["status"]: r["n"] for r in rows}
    ctx.update(statuses=[(value, label, by_status.get(value, 0)) for value, label in S.choices],
               uses_datatables=True, uses_select2=True)
    return render(request, "companies/list.html", ctx)


def users_section(request, ctx):
    ctx.update(counts=User.objects.aggregate(
        providers=Count("id", filter=Q(role=User.Role.PROVIDER)),
        renters=Count("id", filter=Q(role=User.Role.RENTER)),
        admins=Count("id", filter=Q(role=User.Role.ADMIN)),
        unverified=Count("id", filter=Q(email_verified_at__isnull=True)),
        suspended=Count("id", filter=Q(is_active=False)),
    ), roles=User.Role.choices, uses_datatables=True, uses_select2=True)
    return render(request, "companies/users.html", ctx)


@login_required
def company_detail(request, pk):
    company = get_object_or_404(Company.objects.select_related("user"), pk=pk)
    ctx = context_for(request, "admin", "providers" if company.user.is_provider else "renters")
    if ctx is None:
        return wrong_role(request)

    upload = DocumentForm(prefix="doc")
    if request.method == "POST":
        action, note = request.POST.get("action"), request.POST.get("note", "")
        try:
            if action == "doc_upload":
                # An administrator adds a document the company sent another way (e.g. by email).
                upload = DocumentForm(request.POST, request.FILES, prefix="doc")
                if not upload.is_valid():
                    raise services.VerificationError(" ".join(e for errs in upload.errors.values() for e in errs))
                f = upload.cleaned_data["file"]
                Document.objects.create(company=company, doc_type=upload.cleaned_data["doc_type"], file=f,
                                        original_name=f.name[-200:], content_type=upload.content_type, size=f.size)
                messages.success(request, _("File uploaded."))
            elif action == "doc_delete":
                get_object_or_404(Document, pk=request.POST.get("document") or 0, company=company).delete()
                messages.success(request, _("File removed."))
            elif action == "review":
                services.start_review(company, request.user)
                messages.success(request, _("Marked Under Review."))
            elif action == "approve":
                services.approve(company, request.user, request.POST.getlist("checks"), note)
                messages.success(request, _("%(name)s approved.") % {"name": company.name})
            elif action == "info":
                services.request_info(company, request.user, note)
                messages.success(request, _("Additional information requested."))
            elif action == "reject":
                was_verified = company.is_verified
                services.reject(company, request.user, note)
                messages.success(request, _("Approval revoked.") if was_verified else _("Application rejected."))
            elif action in ("doc_accept", "doc_reject"):
                document = get_object_or_404(Document, pk=request.POST.get("document") or 0, company=company)
                services.review_document(document, request.user, action == "doc_accept", note)
                messages.success(request, _("Document accepted.") if action == "doc_accept" else _("Document rejected."))
            else:
                raise Http404
        except services.VerificationError as e:
            messages.error(request, str(e))
        else:
            if action in ("approve", "info", "reject"):
                company.refresh_from_db()
                services.notify(request, company)
        return redirect("companies:detail", pk=company.pk)

    labels = dict(Document.Type.choices)
    missing = company.missing_doc_types()
    ctx.update(
        company=company,
        documents=company.documents.all(),
        required_docs=[(t, labels[t], t not in missing) for t in company.required_doc_types()],
        required_types=company.required_doc_types(),
        checklist=[(k, CHECKS[k]) for k in company.checklist()],
        events=company.events.select_related("actor"),
        decidable=company.status in (*Company.WAITING, S.VERIFIED),
        back=reverse("workspace:admin", args=[ctx["item"].section]),
        upload=upload,
    )
    return render(request, "companies/detail.html", ctx)


@workspace_view("admin", "users")
@require_POST
def user_active(request, ctx, pk):
    """Suspend or restore a provider or renter account."""
    person = get_object_or_404(User, pk=pk)
    if person.role == User.Role.ADMIN or person.pk == request.user.pk:
        messages.error(request, _("Administrator accounts cannot be suspended here."))
    else:
        person.is_active = not person.is_active
        person.save(update_fields=["is_active"])
        messages.success(request, (_("%(name)s restored.") if person.is_active else _("%(name)s suspended."))
                         % {"name": person.name})
    return redirect(request.POST.get("next") if request.POST.get("next", "").startswith("/admin/") else
                    reverse("workspace:admin", args=["users"]))


# ---------- DataTables (server-side) ----------

def _datatable(request, queryset, columns, search_fields, row):
    """Answer one DataTables server-side request.

    columns maps the column name sent by the table to the field it sorts by
    (None: not sortable)."""
    total = queryset.count()
    term = request.GET.get("search[value]", "").strip()[:100]
    if term:
        query = Q()
        for field in search_fields:
            query |= Q(**{f"{field}__icontains": term})
        queryset = queryset.filter(query)
    filtered = queryset.count() if term else total

    order = []
    for i in range(3):
        index = request.GET.get(f"order[{i}][column]")
        if index is None:
            break
        name = request.GET.get(f"columns[{index}][data]")
        field = columns.get(name)
        if field:
            order.append(("-" if request.GET.get(f"order[{i}][dir]") == "desc" else "") + field)
    queryset = queryset.order_by(*order, "-pk") if order else queryset.order_by("-pk")

    try:
        start = max(int(request.GET.get("start", 0)), 0)
        length = int(request.GET.get("length", 25))
    except ValueError:
        start, length = 0, 25
    length = 25 if length <= 0 else min(length, 100)
    try:
        draw = int(request.GET.get("draw", 0))
    except ValueError:
        draw = 0
    return JsonResponse({"draw": draw, "recordsTotal": total, "recordsFiltered": filtered,
                         "data": [row(obj) for obj in queryset[start:start + length]]})


@workspace_view("admin", "companies")
@require_GET
def companies_data(request, ctx):
    queryset = Company.objects.select_related("user", "industry")
    role = request.GET.get("role")
    if role in (User.Role.PROVIDER, User.Role.RENTER):
        queryset = queryset.filter(user__role=role)
    if request.GET.get("bucket") in BUCKETS:
        queryset = queryset.filter(status__in=BUCKETS[request.GET["bucket"]])
    if request.GET.get("status") in S.values:
        queryset = queryset.filter(status=request.GET["status"])

    def row(c):
        url = reverse("companies:detail", args=[c.pk])
        return {
            "company": format_html('<a href="{}"><b>{}</b></a><br><small class="muted">{}</small>', url, c.name, c.reg_no),
            "role": str(c.user.get_role_display()),
            "contact": format_html("{}<br><small class=\"muted\">{} · {}</small>", c.contact, c.phone, c.email),
            "location": c.location or "—",
            "industry": format_html("{}<br><small class=\"muted\">{}</small>", c.industry.label, c.business_category),
            "submitted": _day(c.submitted_at),
            "reviewed": _day(c.reviewed_at),
            "status": _badge(c.get_status_display(), c.badge),
            "open": format_html('<a class="btn ghost sm" href="{}">{}</a>', url, _("View Details")),
        }

    return _datatable(request, queryset,
                      {"company": "name", "role": "user__role", "contact": "contact", "location": "district",
                       "industry": "industry__name", "submitted": "submitted_at", "reviewed": "reviewed_at", "status": "status"},
                      ["name", "reg_no", "license_no", "contact", "email", "phone", "district", "city", "user__email"],
                      row)


@workspace_view("admin", "users")
@require_GET
def users_data(request, ctx):
    queryset = User.objects.select_related("company")
    if request.GET.get("role") in User.Role.values:
        queryset = queryset.filter(role=request.GET["role"])
    if request.GET.get("account") in ("active", "suspended"):
        queryset = queryset.filter(is_active=request.GET["account"] == "active")
    token = get_token(request)
    back = reverse("workspace:admin", args=["users"])

    def row(u):
        company = getattr(u, "company", None)
        if u.role == User.Role.ADMIN or u.pk == request.user.pk:
            action = ""
        else:
            label = _("Restore") if not u.is_active else _("Suspend")
            question = _("Restore this account?") if not u.is_active else _("Suspend this account? The person can no longer sign in.")
            action = format_html(
                '<form method="post" action="{}"><input type="hidden" name="csrfmiddlewaretoken" value="{}">'
                '<input type="hidden" name="next" value="{}">'
                '<button class="btn ghost sm{}" data-confirm="{}">{}</button></form>',
                reverse("companies:user_active", args=[u.pk]), token, back,
                "" if not u.is_active else " danger-text", question, label)
        return {
            "name": format_html('<a href="{}"><b>{}</b></a>{}', reverse("panel:user", args=[u.pk]), u.name,
                                format_html(' <span class="tag">{}</span>', _("Demo")) if u.is_demo else ""),
            "email": format_html("{}<br>{}", u.email, _badge(_("Verified"), "ok") if u.email_verified else _badge(_("Not verified"), "mid")),
            "role": str(u.get_role_display()),
            "company": format_html('<a href="{}">{}</a>', reverse("companies:detail", args=[company.pk]), company.name) if company else "—",
            "joined": _day(u.date_joined),
            "account": _badge(_("Active"), "ok") if u.is_active else _badge(_("Suspended"), "bad"),
            "action": action,
        }

    return _datatable(request, queryset,
                      {"name": "name", "email": "email", "role": "role", "company": "company__name",
                       "joined": "date_joined", "account": "is_active"},
                      ["name", "email", "phone", "company__name"],
                      row)
