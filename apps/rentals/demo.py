"""Demo rentals at every stage, between the demo companies, so the Renter and
Provider demos have something to open. Run again, it puts them back as they were."""
from datetime import datetime, time, timedelta

from django.utils import timezone

# renter email, provider's machine, days from today to the start, length in days, stage
RENTALS = [
    ("padmametal@makron.demo", "CNC Milling Machine (3-Axis VMC)", 20, 5, "pending"),
    ("padmametal@makron.demo", "CNC Turning Lathe Center", 25, 3, "negotiation"),
    ("padmametal@makron.demo", "Hydraulic CNC Press Brake (160-Ton)", 30, 4, "approved"),
    ("padmametal@makron.demo", "Precision Surface Grinding Machine", 6, 4, "confirmed"),
    ("buriganga@makron.demo", "CNC Milling Machine (3-Axis VMC)", -2, 6, "active"),
    ("padmametal@makron.demo", "CNC Fiber Laser Cutting Machine", -30, 5, "completed"),
    ("buriganga@makron.demo", "Precision Surface Grinding Machine", 40, 2, "rejected"),
    # Finished and fully paid, so Earnings and the receipts have history.
    ("buriganga@makron.demo", "CNC Turning Lathe Center", -85, 5, "settled"),
    ("padmametal@makron.demo", "Hydraulic CNC Press Brake (160-Ton)", -60, 4, "settled"),
    ("buriganga@makron.demo", "Precision Surface Grinding Machine", -24, 3, "settled"),
]
USAGE = {
    "CNC Milling Machine (3-Axis VMC)": "Mill 400 aluminium motor brackets for a switchgear order.",
    "CNC Turning Lathe Center": "Turn 1,200 steel shafts for water pumps.",
    "Hydraulic CNC Press Brake (160-Ton)": "Bend 2 mm enclosure panels for distribution boards.",
    "Precision Surface Grinding Machine": "Grind die plates to final thickness.",
    "CNC Fiber Laser Cutting Machine": "Cut 3 mm mild-steel gussets for a bridge railing job.",
}


def seed(stdout=None):
    from apps.accounts.models import User
    from apps.machines.models import Machine

    from . import services
    from .models import Event, Message, Payment, Rental

    S = Rental.Status
    demo_emails = [r[0] for r in RENTALS]
    Rental.objects.filter(renter__user__email__in=demo_emails).delete()
    today = timezone.localdate()
    now = timezone.now()

    for email, machine_name, offset, length, stage in RENTALS:
        renter = User.objects.filter(email=email).first()
        machine = Machine.objects.filter(name=machine_name, is_removed=False).select_related("company__user").first()
        if renter is None or machine is None or not hasattr(renter, "company"):
            continue
        owner = machine.company.user
        start = today + timedelta(days=offset)
        end = start + timedelta(days=length - 1)
        unit, units, rate, total = services.charge(machine, start, end)
        company = renter.company
        rental = Rental.objects.create(
            machine=machine, renter=company, provider=machine.company, start=start, end=end, mode="onsite",
            location=machine.place, usage=USAGE.get(machine_name, "Production run."), business=company.name,
            contact=company.contact, phone=company.phone, unit=unit, units=units, rate=rate, total=total)
        sent = now - timedelta(days=max(3, -offset + 10))
        Rental.objects.filter(pk=rental.pk).update(created_at=sent)
        rental.refresh_from_db()
        history = [(S.PENDING, renter, "Request sent")]

        if stage == "negotiation":
            Message.objects.create(rental=rental, sender=owner, body="We can do it, but the lathe is free one day later.")
            rental.proposal = {"start": (start + timedelta(days=1)).isoformat(), "end": (end + timedelta(days=1)).isoformat(),
                               "total": total - total // 10, "note": "One day later, 10% off for the wait."}
            rental.save(update_fields=["proposal"])
            history += [(S.UNDER_REVIEW, owner, ""), (S.NEGOTIATION, owner, "New terms proposed")]
        elif stage == "rejected":
            history += [(S.REJECTED, owner, "The grinder is booked for our own die work that week.")]
        elif stage in ("approved", "confirmed", "active", "completed", "settled"):
            agreement = services.make_agreement(rental)
            history += [(S.UNDER_REVIEW, owner, ""), (S.APPROVED, owner, "Approved by provider")]
            agreement.provider_at = sent + timedelta(days=1)
            if stage != "approved":
                agreement.renter_at = sent + timedelta(days=1, hours=2)
                for kind, amount, due in services.schedule(rental):
                    if due == Payment.Due.BEFORE_START:  # the advance was paid before the start
                        Payment.objects.create(rental=rental, kind=kind, amount=amount, due=due,
                                               state=Payment.State.PAID, method="bKash",
                                               reference=f"DEMO-{rental.pk:04d}ADV", paid_at=sent + timedelta(days=2),
                                               recorded_by=owner)
                    elif stage == "settled":  # the balance was paid two days after the work
                        paid = timezone.make_aware(datetime.combine(end + timedelta(days=2), time(11)))
                        Payment.objects.create(rental=rental, kind=kind, amount=amount, due=due,
                                               state=Payment.State.PAID, method="Bank transfer",
                                               reference=f"DEMO-{rental.pk:04d}BAL", paid_at=paid, recorded_by=owner)
                    else:  # the balance falls due when the work is finished
                        state = Payment.State.DUE if stage == "completed" else Payment.State.SCHEDULED
                        Payment.objects.create(rental=rental, kind=kind, amount=amount, due=due, state=state)
                history += [(S.PAYMENT_PENDING, renter, "Both parties accepted"),
                            (S.CONFIRMED, owner, "Payment received by provider")]
                if stage in ("active", "completed", "settled"):
                    history.append((S.ACTIVE, owner, "Machine handed over"))
                if stage in ("completed", "settled"):
                    history.append((S.COMPLETED, owner, "Work finished"))
            agreement.save()
            Message.objects.create(rental=rental, sender=renter, body="Thank you. Our operator will bring the drawings.")

        for i, (status, actor, note) in enumerate(history):
            event = Event.objects.create(rental=rental, status=status, actor=actor, note=note)
            Event.objects.filter(pk=event.pk).update(at=sent + timedelta(hours=6 * i))
        Rental.objects.filter(pk=rental.pk).update(status=history[-1][0])
        if stdout:
            stdout.write(f"Created rental   {rental.code} {machine.name} ({history[-1][0]})")
