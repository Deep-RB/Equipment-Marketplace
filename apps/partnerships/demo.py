"""Demo partnership proposals at every stage, sent by the two demo renters to the
Provider demo's machines (Bengal Precision Works). Run again, it puts them back
as they were. Runs after the rental seed, which already removed the demo
renters' rentals (partnership rentals included)."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

TK = 100  # paisa in a taka
# renter, machine, start (days from today), length, model, owner %, stage, project, product, quantity, unit,
# revenue, raw, labour, power, other (taka)
PROPOSALS = [
    ("padmametal@makron.demo", "CNC Turning Lathe Center", 35, 21, "profit", 25, "pending_review",
     "Pump shaft pilot batch", "Stainless pump shafts (25 mm)", 1500, "pieces", 900000, 320000, 110000, 45000, 25000),
    ("buriganga@makron.demo", "Hydraulic CNC Press Brake (160-Ton)", 60, 30, "profit", 30, "under_review",
     "Distribution board enclosures", "1.5 mm enclosure bodies", 800, "sets", 1200000, 550000, 180000, 60000, 40000),
    ("padmametal@makron.demo", "CNC Milling Machine (3-Axis VMC)", 40, 14, "revenue", 20, "negotiation",
     "Aluminium motor brackets", "6061 motor brackets", 2400, "pieces", 600000, 0, 0, 0, 0),
    ("buriganga@makron.demo", "Precision Surface Grinding Machine", 50, 10, "profit", 20, "approved",
     "Busbar die plates", "Ground die plates", 60, "pieces", 350000, 90000, 50000, 20000, 10000),
    ("padmametal@makron.demo", "Hydraulic CNC Press Brake (160-Ton)", -5, 20, "profit", 30, "active",
     "Cable tray run", "Perforated cable trays", 1000, "pieces", 800000, 300000, 120000, 40000, 20000),
    ("buriganga@makron.demo", "CNC Turning Lathe Center", -40, 14, "revenue", 25, "completed",
     "Terminal studs", "Brass terminal studs", 5000, "pieces", 450000, 0, 0, 0, 0),
    ("buriganga@makron.demo", "CNC Milling Machine (3-Axis VMC)", 70, 7, "profit", 15, "rejected",
     "Heat-sink fins", "Machined heat-sink fins", 3000, "pieces", 200000, 80000, 30000, 10000, 5000),
]
NOTES = {
    "negotiation": "Tool wear on aluminium is high on this job. Could you go to 25%?",
    "rejected": "The machine is booked for our own orders that month.",
}


def seed(stdout=None):
    from apps.accounts.models import User
    from apps.machines.models import Machine
    from apps.rentals import services as rentals
    from apps.rentals.models import Event as RentalEvent
    from apps.rentals.models import Message, Rental

    from .models import Proposal, ProposalEvent

    S, R = Proposal.Status, Rental.Status
    Proposal.objects.filter(renter__user__email__in=[p[0] for p in PROPOSALS]).delete()
    today, now = timezone.localdate(), timezone.now()

    for (email, machine_name, offset, length, model, pct, stage, project, product, quantity, unit,
         revenue, raw, labour, power, other) in PROPOSALS:
        renter = User.objects.filter(email=email).first()
        machine = Machine.objects.filter(name=machine_name, is_removed=False).select_related("company__user").first()
        if renter is None or machine is None or not hasattr(renter, "company"):
            continue
        owner, company = machine.company.user, renter.company
        start = today + timedelta(days=offset)
        sent = now - timedelta(days=max(4, -offset + 12))
        proposal = Proposal.objects.create(
            machine=machine, renter=company, provider=machine.company, business=company.name,
            contact=company.contact, phone=company.phone, location=company.location or company.address,
            project=project, product=product, quantity=quantity, unit=unit,
            description=f"{product} for our own orders. Material and drawings come from us; "
                        "the owner's operator runs the machine.",
            duration=f"{length} days", start=start, end=start + timedelta(days=length - 1), model=model,
            pct=Decimal(pct), revenue=revenue * TK, raw=raw * TK, labour=labour * TK, power=power * TK,
            other=other * TK)
        Proposal.objects.filter(pk=proposal.pk).update(created_at=sent)
        proposal.refresh_from_db()
        history = [(S.PENDING_REVIEW, renter, "Proposal submitted")]
        if stage != "pending_review":
            history.append((S.UNDER_REVIEW, owner, ""))
        if stage in ("negotiation", "rejected"):
            history.append((S.NEGOTIATION if stage == "negotiation" else S.REJECTED, owner, NOTES[stage]))
        rental_history = []
        if stage in ("approved", "active", "completed"):
            history.append((S.APPROVED, owner, "Accepted by the equipment owner"))
            rental = Rental.objects.create(
                kind=Rental.Kind.PARTNERSHIP, machine=machine, renter=company, provider=machine.company,
                start=proposal.start, end=proposal.end, mode=Rental.Mode.ONSITE, location=machine.place,
                usage=product, notes=proposal.description, business=company.name, contact=company.contact,
                phone=company.phone, unit=Rental.Unit.SHARE, units=proposal.days, rate=0, total=0,
                share_model=model, share_pct=proposal.pct, status=R.APPROVED)
            Rental.objects.filter(pk=rental.pk).update(created_at=sent + timedelta(days=1))
            proposal.rental = rental
            proposal.save(update_fields=["rental"])
            rental.refresh_from_db()
            agreement = rentals.make_agreement(rental)
            rental_history = [(R.APPROVED, owner, "Partnership proposal accepted")]
            if stage != "approved":
                agreement.provider_at = sent + timedelta(days=1, hours=1)
                agreement.renter_at = sent + timedelta(days=1, hours=3)
                agreement.save()
                rental_history += [(R.CONFIRMED, renter, "Both parties accepted. No advance agreed"),
                                   (R.ACTIVE, owner, "Machine handed over")]
                Message.objects.create(rental=rental, sender=renter, body="Material arrives on the first morning.")
            if stage == "completed":
                rental_history.append((R.COMPLETED, owner, "Work finished"))
                history.append((S.COMPLETED, owner, "Work finished"))
                rental.report = {"amount": 480000 * TK, "note": "5,200 studs delivered. Invoice total for the batch.",
                                 "at": (now - timedelta(days=20)).isoformat()}
                rental.save(update_fields=["report"])
                rental_history.append((R.COMPLETED, renter, "Production report submitted"))
            for i, (status, actor, note) in enumerate(rental_history):
                event = RentalEvent.objects.create(rental=rental, status=status, actor=actor, note=note)
                RentalEvent.objects.filter(pk=event.pk).update(at=sent + timedelta(days=1, hours=6 * i))
            Rental.objects.filter(pk=rental.pk).update(status=rental_history[-1][0])

        for i, (status, actor, note) in enumerate(history):
            event = ProposalEvent.objects.create(proposal=proposal, status=status, actor=actor, note=note)
            ProposalEvent.objects.filter(pk=event.pk).update(at=sent + timedelta(hours=6 * i))
        Proposal.objects.filter(pk=proposal.pk).update(status=history[-1][0],
                                                       note=next((n for _s, _a, n in reversed(history) if n), ""))
        if stdout:
            stdout.write(f"Created proposal {proposal.code} {machine.name} ({history[-1][0]})")
