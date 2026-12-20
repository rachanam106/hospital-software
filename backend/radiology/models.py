import hashlib
import json

from django.db import models
from pydicom.uid import generate_uid


class ImagingStudy(models.Model):
    class Status(models.TextChoices):
        ORDERED = "ORDERED", "Ordered"
        ACQUIRED = "ACQUIRED", "Images uploaded"
        IN_REPORTING = "IN_REPORTING", "In reporting"
        SIGNED = "SIGNED", "Report signed"
        RELEASED = "RELEASED", "Report released"
        CANCELLED = "CANCELLED", "Cancelled"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="imaging_studies")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="imaging_studies")
    investigation = models.ForeignKey("clinical.Investigation", null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="imaging_studies")
    accession_number = models.CharField(max_length=32, editable=False)
    study_instance_uid = models.CharField(max_length=64, default=generate_uid)
    uid_from_dicom = models.BooleanField(default=False)
    modality = models.CharField(max_length=16, blank=True)
    body_part = models.CharField(max_length=100, blank=True)
    description = models.CharField(max_length=255, blank=True)
    study_date = models.DateField(null=True, blank=True)
    referring_physician = models.CharField(max_length=200, blank=True)
    clinical_indication = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ORDERED)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["clinic", "accession_number"], name="unique_accession_per_clinic")]

    def save(self, *args, **kwargs):
        if not self.accession_number:
            last = (ImagingStudy.objects.filter(clinic=self.clinic).order_by("-id")
                    .values_list("accession_number", flat=True).first())
            n = int(last.split("-")[-1]) + 1 if last else 1
            self.accession_number = f"ACC-{n:06d}"
        super().save(*args, **kwargs)


class ImagingSeries(models.Model):
    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    study = models.ForeignKey(ImagingStudy, on_delete=models.CASCADE, related_name="series")
    series_instance_uid = models.CharField(max_length=64, default=generate_uid)
    series_number = models.IntegerField(null=True, blank=True)
    modality = models.CharField(max_length=16, blank=True)
    description = models.CharField(max_length=255, blank=True)
    body_part = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["series_number", "id"]
        constraints = [models.UniqueConstraint(fields=["study", "series_instance_uid"], name="unique_series_in_study")]


class ImagingInstance(models.Model):
    class Format(models.TextChoices):
        DICOM = "DICOM", "DICOM Part 10"
        JPEG = "JPEG", "JPEG"
        PNG = "PNG", "PNG"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    series = models.ForeignKey(ImagingSeries, on_delete=models.CASCADE, related_name="instances")
    sop_instance_uid = models.CharField(max_length=64, default=generate_uid)
    sop_class_uid = models.CharField(max_length=64, blank=True)
    instance_number = models.IntegerField(null=True, blank=True)
    file_format = models.CharField(max_length=5, choices=Format.choices)
    storage_path = models.CharField(max_length=500)   # relative to the private storage root
    preview_path = models.CharField(max_length=500, blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=100)
    size_bytes = models.BigIntegerField()
    sha256 = models.CharField(max_length=64)
    rows = models.IntegerField(null=True, blank=True)
    columns = models.IntegerField(null=True, blank=True)
    number_of_frames = models.IntegerField(default=1)
    metadata = models.JSONField(default=dict, blank=True)  # safe, non-pixel DICOM attributes
    uploaded_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["instance_number", "id"]
        constraints = [models.UniqueConstraint(fields=["series", "sop_instance_uid"], name="unique_sop_in_series")]


class RadiologyReport(models.Model):
    """The working report for a study. Signed content lives in ReportVersion
    rows, which are immutable; this row only holds the current draft."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        SIGNED = "SIGNED", "Signed"
        RELEASED = "RELEASED", "Released"
        AMENDING = "AMENDING", "Amendment in progress"

    EDITABLE = {Status.DRAFT, Status.AMENDING}
    CONTENT_FIELDS = ["clinical_history", "technique", "comparison", "findings", "impression",
                      "recommendations", "structured_fields", "template"]

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE, related_name="radiology_reports")
    study = models.OneToOneField(ImagingStudy, on_delete=models.CASCADE, related_name="report")
    patient = models.ForeignKey("patients.Patient", on_delete=models.CASCADE, related_name="radiology_reports")
    template = models.CharField(max_length=50, default="generic")
    clinical_history = models.TextField(blank=True)
    technique = models.TextField(blank=True)
    comparison = models.TextField(blank=True)
    findings = models.TextField(blank=True)
    impression = models.TextField(blank=True)
    recommendations = models.TextField(blank=True)
    structured_fields = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    pending_amendment_reason = models.TextField(blank=True)
    ai_assisted = models.BooleanField(default=False)
    author = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    released_version = models.ForeignKey("ReportVersion", null=True, blank=True, on_delete=models.PROTECT,
                                         related_name="+")
    released_at = models.DateTimeField(null=True, blank=True)
    released_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def content_snapshot(self) -> dict:
        return {f: getattr(self, f) for f in self.CONTENT_FIELDS}

    @property
    def latest_version(self):
        return self.versions.order_by("-version_number").first()


class ReportVersion(models.Model):
    """Immutable signed snapshot (FR-RAD-13/14/15/19)."""

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    report = models.ForeignKey(RadiologyReport, on_delete=models.CASCADE, related_name="versions")
    version_number = models.PositiveIntegerField()
    content = models.JSONField()
    content_sha256 = models.CharField(max_length=64)
    is_amendment = models.BooleanField(default=False)
    amendment_reason = models.TextField(blank=True)
    ai_assisted = models.BooleanField(default=False)
    signed_by = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="+")
    signed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["version_number"]
        constraints = [models.UniqueConstraint(fields=["report", "version_number"], name="unique_report_version")]

    @staticmethod
    def hash_content(content: dict) -> str:
        return hashlib.sha256(json.dumps(content, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Signed report versions are immutable.")
        self.content_sha256 = self.hash_content(self.content)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Signed report versions cannot be deleted.")

    @property
    def integrity_ok(self) -> bool:
        return self.hash_content(self.content) == self.content_sha256


class ReportDelivery(models.Model):
    """Delivery tracking for released reports (FR-RAD-17)."""

    class Method(models.TextChoices):
        PRINT = "PRINT", "Printed / handed over"
        EMAIL = "EMAIL", "Email"
        WHATSAPP = "WHATSAPP", "WhatsApp"
        REFERRING_DOCTOR = "REFERRING_DOCTOR", "Sent to referring doctor"
        PORTAL = "PORTAL", "Portal download"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SENT = "SENT", "Sent"
        DELIVERED = "DELIVERED", "Delivered"
        FAILED = "FAILED", "Failed"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    report = models.ForeignKey(RadiologyReport, on_delete=models.CASCADE, related_name="deliveries")
    version = models.ForeignKey(ReportVersion, on_delete=models.PROTECT, related_name="deliveries")
    method = models.CharField(max_length=20, choices=Method.choices)
    recipient = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    notes = models.CharField(max_length=500, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    status_updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class AISuggestion(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = "PENDING_REVIEW", "Pending review"
        APPLIED = "APPLIED", "Applied by radiologist"
        REJECTED = "REJECTED", "Rejected"

    clinic = models.ForeignKey("accounts.Clinic", on_delete=models.CASCADE)
    report = models.ForeignKey(RadiologyReport, on_delete=models.CASCADE, related_name="ai_suggestions")
    provider = models.CharField(max_length=100)
    suggestion = models.JSONField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING_REVIEW)
    requested_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
