from django.db import models, transaction


class Patient(models.Model):
    """Demographics only. Clinical history lives in MedicalHistory so that
    front-desk access can never leak it through this model."""

    class Sex(models.TextChoices):
        MALE = "M", "Male"
        FEMALE = "F", "Female"
        OTHER = "O", "Other"
        UNKNOWN = "U", "Unknown"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="patients")
    mrn = models.CharField("Medical record number", max_length=32, editable=False)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    sex = models.CharField(max_length=1, choices=Sex.choices, default=Sex.UNKNOWN)
    phone = models.CharField(max_length=20, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    guardian_name = models.CharField(max_length=200, blank=True)
    emergency_contact = models.CharField(max_length=200, blank=True)
    blood_group = models.CharField(max_length=5, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["clinic", "mrn"], name="unique_mrn_per_clinic")]
        indexes = [models.Index(fields=["clinic", "last_name", "first_name"])]

    def __str__(self) -> str:
        return f"{self.mrn} {self.full_name}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    def save(self, *args, **kwargs):
        if not self.mrn:
            with transaction.atomic():
                last = (Patient.objects.select_for_update().filter(clinic=self.clinic)
                        .order_by("-id").values_list("mrn", flat=True).first())
                n = int(last.split("-")[-1]) + 1 if last else 1
                self.mrn = f"P-{n:06d}"
                return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)


class MedicalHistory(models.Model):
    """Longitudinal clinical history (FR-PAT-05). Clinical access only."""

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    patient = models.OneToOneField(Patient, on_delete=models.CASCADE, related_name="medical_history")
    allergies = models.TextField(blank=True)
    chronic_conditions = models.TextField(blank=True)
    past_medical_history = models.TextField(blank=True)
    past_surgical_history = models.TextField(blank=True)
    family_history = models.TextField(blank=True)
    current_medications = models.TextField(blank=True)
    notes = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
