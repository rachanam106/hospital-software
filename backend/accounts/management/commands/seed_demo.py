"""
Synthetic demo data for local development and the public demo deploy.
NEVER use real patient data (SRS 10.5).

    python manage.py seed_demo            # creates clinic "Demo Radiology Clinic" + staff
    python manage.py seed_demo --password "..."  # shared password for demo staff

Idempotent: re-running does nothing if the demo clinic exists.
"""
import os

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import Clinic, Membership, User
from accounts.roles import Role
from billing.models import Service
from patients.models import Patient

STAFF = [
    ("demo_owner", "Priya", "Owner", [Role.OWNER]),
    ("demo_admin", "Arun", "Admin", [Role.ADMIN]),
    ("demo_doctor", "Dr. Meera", "Iyer", [Role.DOCTOR]),
    ("demo_radiologist", "Dr. Kiran", "Shetty", [Role.RADIOLOGIST]),
    ("demo_reception", "Sana", "Desk", [Role.RECEPTIONIST]),
    ("demo_billing", "Ravi", "Accounts", [Role.BILLING]),
]
PATIENTS = [
    ("Anil", "Kumar", "1980-04-12", "M", "9000000101"),
    ("Lakshmi", "Nair", "1992-09-30", "F", "9000000102"),
    ("Rohan", "Das", "2015-01-05", "M", "9000000103"),
    ("Fatima", "Sheikh", "1975-12-21", "F", "9000000104"),
]
SERVICES = [
    ("CONS", "Consultation", "Consultation", "500"),
    ("XR-CH", "X-Ray Chest PA", "Imaging", "450"),
    ("US-AB", "Ultrasound Abdomen", "Imaging", "1200"),
    ("CT-BR", "CT Brain (plain)", "Imaging", "3000"),
    ("MR-KN", "MRI Knee", "Imaging", "6500"),
]


class Command(BaseCommand):
    help = "Create a synthetic demo clinic with one user per role."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=os.environ.get("DEMO_PASSWORD", "Demo-Clinic-2026!"))
        parser.add_argument("--specialty", default="radiology")

    @transaction.atomic
    def handle(self, *args, **o):
        if Clinic.objects.filter(name="Demo Radiology Clinic").exists():
            self.stdout.write("Demo clinic already exists; nothing to do.")
            return
        clinic = Clinic.objects.create(name="Demo Radiology Clinic", specialty=o["specialty"],
                                       address="12 MG Road, Bengaluru (synthetic)", phone="080-00000000",
                                       setup_completed=True)
        for username, first, last, roles in STAFF:
            u = User.objects.filter(username=username).first()
            if u is None:
                u = User(username=username, first_name=first, last_name=last)
                u.set_password(o["password"])
                u.save()
            Membership.objects.get_or_create(user=u, clinic=clinic, defaults={"roles": roles})
        for first, last, dob, sex, phone in PATIENTS:
            Patient.objects.create(clinic=clinic, first_name=first, last_name=last, date_of_birth=dob,
                                   sex=sex, phone=phone)
        for code, name, cat, price in SERVICES:
            Service.objects.create(clinic=clinic, code=code, name=name, category=cat, price=price)
        self.stdout.write(self.style.SUCCESS(
            f"Demo clinic created. Users: {', '.join(s[0] for s in STAFF)} / password: {o['password']}"))
        self.stdout.write("Synthetic data only. Do not upload real patient data.")
