"""Demo reviews, disputes, notifications and assistant questions (Phase 9).
Rentals are recreated by rentals.demo first, which removes their old reviews
and disputes; this adds new ones to the completed and running demo rentals."""
from datetime import timedelta

from django.utils import timezone

DEMO_DOMAIN = "@makron.demo"

# (machine name, renter email, renter's scores, renter's words, provider's scores or None, provider's words)
REVIEWS = [
    ("CNC Fiber Laser Cutting Machine", "padmametal@makron.demo", (5, 5, 5, 4, 5),
     "Clean cuts on every gusset and the operator knew the machine well. We will book it again.",
     (5, 5, 5, 5, 5), "Returned the bed clean and paid on time."),
    ("CNC Turning Lathe Center", "buriganga@makron.demo", (4, 4, 5, 4, 3),
     "Accurate shafts. Setup on the first day took longer than agreed.", None, ""),
    ("Hydraulic CNC Press Brake (160-Ton)", "padmametal@makron.demo", (4, 5, 4, 4, 4),
     "Panels bent to drawing. The tooling change needed an extra hour.", (4, 4, 4, 5, 4),
     "Careful with the dies; one late start."),
    ("Precision Surface Grinding Machine", "buriganga@makron.demo", (3, 3, 4, 3, 3),
     "Finish was fine but the coolant had to be replaced before we could start.", None, ""),
]

QUESTIONS = [  # (days ago, question, outcome, industry, category, results)
    (1, "I need machines for garment production", "matched", "Garments & Textile", "", 2),
    (1, "cnc machine in gazipur under 20000 tk", "matched", "Other", "CNC Machining", 1),
    (2, "how does payment work", "info", "", "", 0),
    (3, "packaging", "clarify", "", "", 0),
    (4, "grain dryer in Bogura", "none", "Food & Agro-processing", "Drying", 0),
    (5, "আমার সেলাই মেশিন দরকার", "matched", "Garments & Textile", "Industrial Sewing", 1),
    (6, "I want to rent out my machine", "info", "", "", 0),
    (8, "laser cutting for 3 mm steel", "matched", "Other", "Laser Cutting", 1),
    (9, "concrete mixer for a road job", "none", "Construction", "Concrete Mixing", 0),
    (12, "call me on [number]", "clarify", "", "", 0),
    (15, "injection molding machine", "none", "Plastics", "Injection Molding", 0),
    (20, "press brake", "matched", "Other", "Sheet Metal Forming", 1),
]


def seed(stdout=None):
    from django.urls import reverse

    from apps.accounts.models import User
    from apps.assistant.models import ChatLog
    from apps.notifications.models import Notification
    from apps.rentals.models import Rental

    from .models import Dispute, Review

    now = timezone.now()
    S = Rental.Status

    def scores(values):
        return dict(zip(("rating", "quality", "reliability", "communication", "timeliness"), values))

    def stamp(model, pk, when):
        model.objects.filter(pk=pk).update(created_at=when)

    for name, email, renter_scores, renter_text, owner_scores, owner_text in REVIEWS:
        rental = (Rental.objects.filter(machine__name=name, renter__user__email=email, status=S.COMPLETED)
                  .select_related("renter__user", "provider__user", "machine").order_by("-end").first())
        if rental is None:
            continue
        when = timezone.make_aware(timezone.datetime.combine(rental.end + timedelta(days=2),
                                                             timezone.datetime.min.time())) + timedelta(hours=11)
        review = Review.objects.create(rental=rental, machine=rental.machine, author=rental.renter.user,
                                       target=rental.provider.user, body=renter_text, **scores(renter_scores))
        stamp(Review, review.pk, when)
        if owner_scores:
            review = Review.objects.create(rental=rental, machine=rental.machine, author=rental.provider.user,
                                           target=rental.renter.user, by_provider=True, body=owner_text,
                                           **scores(owner_scores))
            stamp(Review, review.pk, when + timedelta(hours=3))
        if stdout:
            stdout.write(f"Reviewed rental  {rental.code} {name}")

    disputes = []
    running = Rental.objects.filter(status=S.ACTIVE, renter__user__email__endswith=DEMO_DOMAIN) \
        .select_related("renter__user", "provider__user").first()
    if running:
        disputes.append(Dispute.objects.create(
            rental=running, author=running.renter.user, category=Dispute.Category.DAMAGE,
            details="The spindle stopped twice on the second day. The provider's technician is checking it, "
                    "and we ask for the lost day to be taken off the charge."))
    finished = Rental.objects.filter(status=S.COMPLETED, machine__name="Precision Surface Grinding Machine",
                                     renter__user__email__endswith=DEMO_DOMAIN).select_related("renter__user").first()
    if finished:
        admin = User.objects.filter(role=User.Role.ADMIN, email__endswith=DEMO_DOMAIN).first()
        disputes.append(Dispute.objects.create(
            rental=finished, author=finished.renter.user, category=Dispute.Category.LATE,
            details="The machine was handed over a day late because the coolant had to be replaced.",
            status=Dispute.Status.RESOLVED, refund=Dispute.Refund.NONE, decided_by=admin,
            resolution="The provider extended the rental by one day at no charge, as the terms allow. No refund."))
    for dispute in disputes:
        if dispute.status != Dispute.Status.OPEN:   # decided a while ago, after the rental ended
            Dispute.objects.filter(pk=dispute.pk).update(created_at=now - timedelta(days=12),
                                                         updated_at=now - timedelta(days=9))
        if stdout:
            stdout.write(f"Created dispute  {dispute.rental.code} {dispute.get_category_display()}")

    # Notifications: a few for each demo account, newest unread.
    Notification.objects.filter(user__email__endswith=DEMO_DOMAIN).delete()
    people = {u.email: u for u in User.objects.filter(email__endswith=DEMO_DOMAIN)}

    def note(email, text, link, hours, read=False, kind=Notification.Kind.OTHER):
        user = people.get(email)
        if user is None:
            return
        n = Notification.objects.create(user=user, text=text, link=link, kind=kind,
                                        read_at=now - timedelta(hours=hours - 1) if read else None)
        Notification.objects.filter(pk=n.pk).update(created_at=now - timedelta(hours=hours))

    K = Notification.Kind
    for rental in Rental.objects.filter(provider__user__email__endswith=DEMO_DOMAIN).select_related(
            "provider__user", "renter__user").order_by("-created_at")[:6]:
        link = reverse("rentals:detail", args=[rental.pk])
        if rental.status == S.PENDING:
            note(rental.provider.user.email, "New rental request received", link, 5, kind=K.REQUESTS)
        elif rental.status == S.APPROVED:
            note(rental.renter.user.email, "Request approved. Please review and accept the agreement", link, 30,
                 read=True, kind=K.REQUESTS)
    for review in Review.objects.filter(rental__renter__user__email__endswith=DEMO_DOMAIN).select_related("target"):
        note(review.target.email, "You received a review", reverse("rentals:detail", args=[review.rental_id]),
             (now - review.created_at).total_seconds() // 3600, read=True, kind=K.REQUESTS)
    for dispute in disputes:
        link = reverse("rentals:detail", args=[dispute.rental_id])
        if dispute.status == Dispute.Status.OPEN:
            note(dispute.rental.provider.user.email, "A dispute or cancellation request was opened", link, 2,
                 kind=K.REQUESTS)
            for email, user in people.items():
                if user.is_platform_admin:
                    note(email, "A dispute needs review", reverse("workspace:admin", args=["disputes"]), 2)
        else:
            note(dispute.rental.renter.user.email, "A dispute was updated", link, 200, read=True, kind=K.REQUESTS)
    for email, user in people.items():
        if user.is_provider or user.is_renter:
            note(email, "Your company verification status changed",
                 reverse(f"workspace:{user.space}", args=["company-profile" if user.is_provider else "profile"]),
                 24 * 40, read=True, kind=K.VERIFICATION)

    # Questions to the assistant (no account is stored).
    ChatLog.objects.all().delete()
    for days, query, outcome, industry, category, results in QUESTIONS:
        log = ChatLog.objects.create(query=query, outcome=outcome, industry=industry, category=category,
                                     results=results, lang="bn" if any("ঀ" <= c <= "৿" for c in query) else "en")
        ChatLog.objects.filter(pk=log.pk).update(created_at=now - timedelta(days=days, hours=len(query) % 9))
    if stdout:
        stdout.write(f"Created {Notification.objects.filter(user__email__endswith=DEMO_DOMAIN).count()} notifications "
                     f"and {len(QUESTIONS)} assistant questions")
