from django.db import models


class Consultation(models.Model):
    """Doctor's encounter note (FR-EMR-01..08). Specialty fields go in `observations`."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        FINAL = "FINAL", "Finalized"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="consultations")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="consultations")
    visit = models.OneToOneField("scheduling.Visit", null=True, blank=True, on_delete=models.SET_NULL,
                                 related_name="consultation")
    doctor = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="consultations")
    specialty = models.CharField(max_length=32, blank=True)
    chief_complaint = models.TextField(blank=True)
    history_of_present_illness = models.TextField(blank=True)
    observations = models.JSONField(default=dict, blank=True)
    clinical_notes = models.TextField(blank=True)
    diagnosis = models.TextField(blank=True)
    plan = models.TextField(blank=True)
    follow_up_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    finalized_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class Prescription(models.Model):
    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="prescriptions")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="prescriptions")
    consultation = models.ForeignKey(Consultation, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="prescriptions")
    doctor = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="prescriptions")
    notes = models.TextField(blank=True)
    advice = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class PrescriptionItem(models.Model):
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name="items")
    medicine = models.CharField(max_length=200)
    dosage = models.CharField(max_length=100, blank=True)
    route = models.CharField(max_length=50, blank=True, default="Oral")
    frequency = models.CharField(max_length=100, blank=True)
    duration = models.CharField(max_length=100, blank=True)
    instructions = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["id"]


class Investigation(models.Model):
    """A requested test (FR-INV). Imaging investigations link to ImagingStudy."""

    class Category(models.TextChoices):
        LAB = "LAB", "Laboratory"
        IMAGING = "IMAGING", "Imaging"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        REQUESTED = "REQUESTED", "Requested"
        SCHEDULED = "SCHEDULED", "Scheduled"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    class Priority(models.TextChoices):
        ROUTINE = "ROUTINE", "Routine"
        URGENT = "URGENT", "Urgent"
        STAT = "STAT", "STAT"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="investigations")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="investigations")
    consultation = models.ForeignKey(Consultation, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="investigations")
    requested_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="investigations_requested")
    category = models.CharField(max_length=10, choices=Category.choices, default=Category.LAB)
    test_name = models.CharField(max_length=200)
    modality = models.CharField(max_length=16, blank=True, help_text="For imaging: CR, DX, CT, MR, US, MG ...")
    body_part = models.CharField(max_length=100, blank=True)
    clinical_indication = models.TextField(blank=True)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.ROUTINE)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.REQUESTED)
    result_text = models.TextField(blank=True)
    result_recorded_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL,
                                           related_name="+")
    result_recorded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
