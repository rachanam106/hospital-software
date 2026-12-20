"""
Private owner provisioning (SRS 10.4). No public signup exists.

    python manage.py bootstrap_clinic --clinic-name "Demo Clinic" \
        --specialty radiology --username owner --email owner@example.com

The password comes from --password, or the BOOTSTRAP_OWNER_PASSWORD env var,
or is generated and printed once. The owner must change it on first login.
Refuses to run twice unless --allow-additional-clinic is passed.
"""
import os
import secrets

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Clinic, Membership, User
from accounts.roles import Role
from accounts.specialties import SPECIALTIES
from audit.utils import audit


class Command(BaseCommand):
    help = "Provision the initial clinic and its OWNER account."

    def add_arguments(self, parser):
        parser.add_argument("--clinic-name", required=True)
        parser.add_argument("--specialty", default="general_medicine", choices=sorted(SPECIALTIES))
        parser.add_argument("--username", required=True)
        parser.add_argument("--email", default="")
        parser.add_argument("--password", default=None)
        parser.add_argument("--superuser", action="store_true",
                            help="Also make the owner a Django superuser (admin site access).")
        parser.add_argument("--allow-additional-clinic", action="store_true",
                            help="Provision another tenant even though clinics already exist.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if Clinic.objects.exists() and not opts["allow_additional_clinic"]:
            raise CommandError("A clinic already exists. Bootstrap has already run "
                               "(use --allow-additional-clinic to add another tenant).")
        if User.objects.filter(username__iexact=opts["username"]).exists():
            raise CommandError(f"User '{opts['username']}' already exists.")

        password = opts["password"] or os.environ.get("BOOTSTRAP_OWNER_PASSWORD")
        generated = False
        if not password:
            password = secrets.token_urlsafe(12)
            generated = True

        clinic = Clinic.objects.create(name=opts["clinic_name"], specialty=opts["specialty"])
        user = User(username=opts["username"], email=opts["email"], must_change_password=True,
                    is_staff=opts["superuser"], is_superuser=opts["superuser"])
        user.set_password(password)
        user.save()
        Membership.objects.create(user=user, clinic=clinic, roles=[Role.OWNER])
        audit(None, "clinic.bootstrap", clinic, {"owner": user.username}, clinic=clinic, user=user)

        self.stdout.write(self.style.SUCCESS(
            f"Clinic '{clinic.name}' (id={clinic.id}) created with owner '{user.username}'."))
        if generated:
            self.stdout.write(f"Temporary password (shown once): {password}")
        self.stdout.write("The owner must change this password at first login.")
