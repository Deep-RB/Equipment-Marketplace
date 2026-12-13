"""Reviews and disputes: the forms on the rental page, the machine page's
Reviews and Ratings, the Reviews page in each workspace and the administrator's
Reviews and Disputes (makron/web/src/trust.tsx, request.tsx, dash.tsx, admin.tsx)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Case, Count, Value, When
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.machines.models import Machine
from apps.rentals.models import Rental

from . import services
from .forms import DecisionForm, DisputeForm, ReviewForm
from .models import Dispute, Review, rounded_rating


def _next(request, fallback):
    target = request.POST.get("next") or ""
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


def _errors(request, form):
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)


def with_edit_forms(reviews, user):
    """Attach an edit form to the reviews this person may still change."""
    for review in reviews:
        review.mine = review.author_id == user.pk
        if review.mine and not review.hidden:
            review.form = ReviewForm(instance=review, by_provider=review.by_provider, prefix=f"r{review.pk}")
    return reviews


# ---------- on the rental page ----------

def rental_context(rental, user):
    """What the rental page shows about reviews and disputes."""
    side = services.party(rental, user)
    reviews = with_edit_forms(list(rental.reviews.select_related("rental__provider", "rental__renter")), user)
    ctx = {"reviews": reviews, "disputes": list(rental.disputes.all())}
    if services.can_review(rental, user):
        ctx["review_form"] = ReviewForm(by_provider=side == "provider")
    if side:
        ctx["dispute_form"] = DisputeForm()
        if rental.status == Rental.Status.CONFIRMED:
            ctx["cancel_request_form"] = DisputeForm(cancellation=True)
    return ctx


def _rental(request, pk):
    return get_object_or_404(Rental.objects.for_user(request.user).select_related("machine", "renter", "provider"),
                             pk=pk)


@login_required
@require_POST
def write_review(request, pk):
    rental = _rental(request, pk)
    form = ReviewForm(request.POST, by_provider=services.party(rental, request.user) == "provider")
    if form.is_valid():
        try:
            services.write_review(rental, request.user, form)
            messages.success(request, _("Review submitted"))
        except services.TrustError as e:
            messages.error(request, str(e))
    else:
        _errors(request, form)
    return redirect(reverse("rentals:detail", args=[rental.pk]) + "#reviews")


@login_required
@require_POST
def edit_review(request, pk):
    review = get_object_or_404(Review, pk=pk, author=request.user)
    fallback = reverse("rentals:detail", args=[review.rental_id]) + "#reviews"
    form = ReviewForm(request.POST, instance=review, by_provider=review.by_provider, prefix=f"r{review.pk}")
    if form.is_valid():
        try:
            services.edit_review(review, request.user, form)
            messages.success(request, _("Review updated"))
        except services.TrustError as e:
            messages.error(request, str(e))
    else:
        _errors(request, form)
    return redirect(_next(request, fallback))


@login_required
@require_POST
def delete_review(request, pk):
    review = get_object_or_404(Review, pk=pk, author=request.user)
    fallback = reverse("rentals:detail", args=[review.rental_id]) + "#reviews"
    try:
        services.delete_review(review, request.user)
        messages.success(request, _("Review deleted"))
    except services.TrustError as e:
        messages.error(request, str(e))
    return redirect(_next(request, fallback))


@login_required
@require_POST
def open_dispute(request, pk):
    rental = _rental(request, pk)
    cancellation = request.POST.get("category") == Dispute.Category.CANCELLATION
    form = DisputeForm(request.POST, request.FILES, cancellation=cancellation)
    if form.is_valid():
        try:
            services.open_dispute(rental, request.user, form)
            messages.success(request, _("Cancellation requested. An administrator will review it")
                             if cancellation else _("Dispute submitted"))
        except services.TrustError as e:
            messages.error(request, str(e))
    else:
        _errors(request, form)
    return redirect(reverse("rentals:detail", args=[rental.pk]) + "#disputes")


@login_required
def evidence(request, pk):
    """A dispute's evidence, for the two companies and administrators only."""
    dispute = get_object_or_404(Dispute.objects.select_related("rental__renter", "rental__provider"), pk=pk)
    rental = dispute.rental
    if not (request.user.is_platform_admin or request.user.pk in (rental.renter.user_id, rental.provider.user_id)):
        raise Http404
    if not dispute.evidence:
        raise Http404
    try:
        handle = dispute.evidence.open("rb")
    except FileNotFoundError:
        raise Http404 from None
    response = FileResponse(handle, content_type=dispute.evidence_type or "application/octet-stream",
                            filename=dispute.evidence_name or "evidence")
    response["Content-Security-Policy"] = "sandbox"
    response["Cache-Control"] = "private, no-store"
    return response


# ---------- on the machine page ----------

REVIEW_SORTS = {"recent": ("-created_at", "-pk"), "high": ("-rating", "-created_at"), "low": ("rating", "-created_at")}


def machine_context(request, machine):
    """The prototype's MachineReviews: average, a 5-to-1 breakdown and the reviews."""
    sort = request.GET.get("reviews") if request.GET.get("reviews") in REVIEW_SORTS else "recent"
    reviews = Review.objects.of_machines().filter(machine=machine).select_related("rental__renter")
    counts = dict(reviews.order_by().values_list("rating").annotate(n=Count("pk")))
    total = sum(counts.values())
    average = rounded_rating(sum(k * v for k, v in counts.items()) / total) if total else None
    user = request.user
    waiting = None
    if user.is_authenticated and user.is_renter:
        waiting = Rental.objects.filter(machine=machine, renter__user=user, status=Rental.Status.COMPLETED) \
            .exclude(reviews__author=user).first()
    return {"review_list": with_edit_forms(list(reviews.order_by(*REVIEW_SORTS[sort])), user),
            "review_sort": sort, "review_total": total, "review_average": average,
            "review_bars": [{"stars": n, "count": counts.get(n, 0),
                             "width": round(100 * counts.get(n, 0) / total, 1) if total else 0} for n in (5, 4, 3, 2, 1)],
            "review_waiting": waiting}


# ---------- workspace Reviews ----------

def reviews_section(request, ctx):
    """/owner/reviews/ and /sme/reviews/: written by you, and about you (dash.tsx: Reviews)."""
    user = request.user
    base = Review.objects.select_related("machine", "rental__provider", "rental__renter")
    ctx.update(written=with_edit_forms(list(base.filter(author=user)), user),
               about=list(base.filter(target=user, hidden=False)))
    return render(request, "trust/reviews.html", ctx)


# ---------- administrator ----------

def admin_reviews(request, ctx):
    """/admin/reviews/: ratings by machine, then every review with Hide / Restore / Remove."""
    if request.method == "POST":
        review = get_object_or_404(Review, pk=request.POST.get("id") or 0)
        action = request.POST.get("action")
        try:
            if action == "hide":
                services.set_visibility(review, True, request.POST.get("reason", ""))
                messages.success(request, _("Review hidden"))
            elif action == "restore":
                services.set_visibility(review, False)
                messages.success(request, _("Review restored"))
            elif action == "remove":
                review.delete()
                messages.success(request, _("Review removed"))
        except services.TrustError as e:
            messages.error(request, str(e))
        return redirect(request.path)
    rated = Machine.objects.filter(is_removed=False).with_rating().filter(review_count__gt=0) \
        .select_related("company").order_by("-rating_avg", "name")
    ctx.update(rated=rated, reviews=Review.objects.select_related("machine", "author", "rental__provider",
                                                                  "rental__renter"),
               uses_datatables=True)
    return render(request, "trust/admin_reviews.html", ctx)


def admin_disputes(request, ctx):
    """/admin/disputes/: every dispute, undecided ones first and unfolded, each with its decision form."""
    waiting = Case(When(status__in=[Dispute.Status.OPEN, Dispute.Status.UNDER_REVIEW], then=Value(0)), default=Value(1))
    disputes = list(Dispute.objects.select_related("rental__machine", "rental__renter", "rental__provider", "author")
                    .order_by(waiting, "-created_at", "-pk"))
    failed = None
    if request.method == "POST":
        dispute = get_object_or_404(Dispute.objects.select_related("rental__renter", "rental__provider"),
                                    pk=request.POST.get("id") or 0)
        form = DecisionForm(request.POST, instance=dispute, prefix=f"d{dispute.pk}")
        if form.is_valid():
            services.decide(dispute, request.user, form)
            messages.success(request, _("Decision saved"))
            return redirect(request.path)
        messages.error(request, _("Please correct the highlighted fields."))
        failed = form
    for d in disputes:
        d.form = failed if failed is not None and failed.instance.pk == d.pk else DecisionForm(instance=d,
                                                                                              prefix=f"d{d.pk}")
    ctx.update(disputes=disputes)
    return render(request, "trust/admin_disputes.html", ctx)
