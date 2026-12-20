from django.contrib.auth.models import AbstractUser
from django.db import models

from .roles import Role
from .specialties import SPECIALTY_CHOICES


class User(AbstractUser):
    """Platform user. Clinic access comes only from Membership rows."""

    must_change_password = models.BooleanField(default=False)
    phone = models.CharField(max_length=20, blank=True)


class Clinic(models.Model):
    """A tenant. Every clinic-owned record carries a FK to this."""

    name = models.CharField(max_length=200)
    specialty = models.CharField(max_length=32, choices=SPECIALTY_CHOICES, default="general_medicine")
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    registration_number = models.CharField(max_length=64, blank=True)
    # Free-form per-clinic configuration: enabled modules, consultation fee,
    # billing-before-consultation flag, custom fields, etc.
    settings = models.JSONField(default=dict, blank=True)
    setup_completed = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class Branch(models.Model):
    """Optional clinic branch (FR-TEN-06). Kept minimal for the MVP."""

    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="branches")
    name = models.CharField(max_length=200)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.clinic.name} / {self.name}"


class Membership(models.Model):
    """Associates a user with a clinic and one or more roles."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="memberships")
    clinic = models.ForeignKey(Clinic, on_delete=models.CASCADE, related_name="memberships")
    roles = models.JSONField(default=list)  # list of Role values
    department = models.CharField(max_length=100, blank=True)
    specialization = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "clinic"], name="unique_user_clinic")]

    def __str__(self) -> str:
        return f"{self.user.username} @ {self.clinic.name} {self.roles}"

    def has_role(self, *roles: str) -> bool:
        return any(r in self.roles for r in roles)

    @property
    def is_clinician(self) -> bool:
        return self.has_role(Role.DOCTOR, Role.RADIOLOGIST)
