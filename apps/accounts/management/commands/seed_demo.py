from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.accounts.demo import DEMO_ACCOUNTS
from apps.accounts.models import User


class Command(BaseCommand):
    help = ("Create or refresh the demo provider, renter and administrator accounts and the demo "
            "companies (some waiting for verification). "
            "They can sign in with one tap on the login page when DEMO_MODE=1.")

    def add_arguments(self, parser):
        parser.add_argument("--password", help="Also give the demo accounts this password (default: no password).")

    def handle(self, *args, **options):
        now = timezone.now()
        for role, (email, name, _label, _who) in DEMO_ACCOUNTS.items():
            user, created = User.objects.get_or_create(email=email, defaults={"name": name, "role": role})
            user.name, user.role, user.is_demo, user.is_active = name, role, True, True
            user.phone = user.phone or "01700000000"
            user.email_verified_at = user.email_verified_at or now
            if options["password"]:
                user.set_password(options["password"])
            elif created:
                user.set_unusable_password()
            user.save()
            self.stdout.write(f"{'Created' if created else 'Updated'} {role:8} {email}")
        from apps.companies.demo import seed as seed_companies

        seed_companies(self.stdout)

        from apps.machines.demo import seed as seed_machines

        seed_machines(self.stdout)

        from apps.rentals.demo import seed as seed_rentals

        seed_rentals(self.stdout)

        from apps.partnerships.demo import seed as seed_partnerships

        seed_partnerships(self.stdout)

        from apps.trust.demo import seed as seed_trust

        seed_trust(self.stdout)
        self.stdout.write(self.style.SUCCESS("Demo accounts ready. Set DEMO_MODE=1 in .env to show the one-tap buttons."))
