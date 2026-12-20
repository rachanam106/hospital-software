from django.db import models
from django.utils import timezone


class Appointment(models.Model):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Scheduled"
        CHECKED_IN = "CHECKED_IN", "Checked in"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        NO_SHOW = "NO_SHOW", "No show"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="appointments")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="appointments")
    doctor = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="appointments")
    scheduled_at = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveIntegerField(default=15)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SCHEDULED)
    booking_notes = models.CharField(max_length=500, blank=True,
                                     help_text="Front-desk notes only. No clinical information.")
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["scheduled_at"]


class Visit(models.Model):
    """A patient encounter and its place in the queue (FR-APT-02/05/06)."""

    class Type(models.TextChoices):
        APPOINTMENT = "APPOINTMENT", "Appointment"
        WALK_IN = "WALK_IN", "Walk-in"

    class Status(models.TextChoices):
        CHECKED_IN = "CHECKED_IN", "Checked in"
        WAITING = "WAITING", "Waiting"
        IN_CONSULTATION = "IN_CONSULTATION", "In consultation"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    # Allowed transitions. Anything else is rejected server-side.
    TRANSITIONS = {
        Status.CHECKED_IN: {Status.WAITING, Status.IN_CONSULTATION, Status.CANCELLED},
        Status.WAITING: {Status.IN_CONSULTATION, Status.CANCELLED},
        Status.IN_CONSULTATION: {Status.COMPLETED, Status.WAITING},
        Status.COMPLETED: set(),
        Status.CANCELLED: set(),
    }

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="visits")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="visits")
    doctor = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="visits")
    appointment = models.OneToOneField(Appointment, null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="visit")
    visit_type = models.CharField(max_length=20, choices=Type.choices, default=Type.WALK_IN)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CHECKED_IN)
    visit_date = models.DateField(default=timezone.localdate, db_index=True)
    queue_number = models.PositiveIntegerField(default=0)
    checked_in_at = models.DateTimeField(default=timezone.now)
    consultation_started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["visit_date", "queue_number"]

    def save(self, *args, **kwargs):
        if not self.queue_number:
            last = (Visit.objects.filter(clinic=self.clinic, visit_date=self.visit_date)
                    .aggregate(m=models.Max("queue_number"))["m"]) or 0
            self.queue_number = last + 1
        super().save(*args, **kwargs)
