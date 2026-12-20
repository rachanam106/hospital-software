from rest_framework import serializers

from accounts.roles import Cap
from clinical.models import Investigation
from scheduling.serializers import _validate_tenant_patient

from .models import (AISuggestion, ImagingInstance, ImagingSeries, ImagingStudy, RadiologyReport,
                     ReportDelivery, ReportVersion)
from .templates import REPORT_TEMPLATES


def _name(u):
    return (u.get_full_name() or u.username) if u else None


class ImagingInstanceSerializer(serializers.ModelSerializer):
    has_preview = serializers.SerializerMethodField()

    class Meta:
        model = ImagingInstance
        fields = ["id", "sop_instance_uid", "instance_number", "file_format", "original_filename",
                  "content_type", "size_bytes", "sha256", "rows", "columns", "number_of_frames",
                  "metadata", "has_preview", "created_at"]

    def get_has_preview(self, obj):
        return bool(obj.preview_path) or obj.file_format in ("JPEG", "PNG")


class ImagingSeriesSerializer(serializers.ModelSerializer):
    instances = ImagingInstanceSerializer(many=True, read_only=True)

    class Meta:
        model = ImagingSeries
        fields = ["id", "series_instance_uid", "series_number", "modality", "description", "body_part", "instances"]


class ImagingStudyListSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    instance_count = serializers.SerializerMethodField()
    report_id = serializers.SerializerMethodField()
    report_status = serializers.SerializerMethodField()

    class Meta:
        model = ImagingStudy
        fields = ["id", "accession_number", "patient", "patient_name", "patient_mrn", "investigation",
                  "study_instance_uid", "modality", "body_part", "description", "study_date",
                  "referring_physician", "clinical_indication", "status", "instance_count", "report_id",
                  "report_status", "created_at", "updated_at"]
        read_only_fields = ["id", "accession_number", "study_instance_uid", "status", "created_at", "updated_at"]

    def get_instance_count(self, obj):
        return ImagingInstance.objects.filter(series__study=obj).count()

    def get_report_id(self, obj):
        r = getattr(obj, "report", None)
        return r.id if r else None

    def get_report_status(self, obj):
        r = getattr(obj, "report", None)
        return r.status if r else None

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate(self, attrs):
        inv = attrs.get("investigation")
        patient = attrs.get("patient") or (self.instance.patient if self.instance else None)
        if inv is not None:
            if inv.clinic_id != self.context["clinic"].id or inv.patient_id != patient.id:
                raise serializers.ValidationError({"investigation": "Investigation does not belong to this patient."})
            if inv.category != Investigation.Category.IMAGING:
                raise serializers.ValidationError({"investigation": "Not an imaging investigation."})
        return attrs


class ImagingStudyDetailSerializer(ImagingStudyListSerializer):
    series = ImagingSeriesSerializer(many=True, read_only=True)

    class Meta(ImagingStudyListSerializer.Meta):
        fields = ImagingStudyListSerializer.Meta.fields + ["series"]


class ReportVersionSerializer(serializers.ModelSerializer):
    signed_by_name = serializers.SerializerMethodField()
    integrity_ok = serializers.BooleanField(read_only=True)

    class Meta:
        model = ReportVersion
        fields = ["id", "version_number", "content", "content_sha256", "integrity_ok", "is_amendment",
                  "amendment_reason", "ai_assisted", "signed_by", "signed_by_name", "signed_at"]

    def get_signed_by_name(self, obj):
        return _name(obj.signed_by)


class ReportDeliverySerializer(serializers.ModelSerializer):
    version_number = serializers.IntegerField(source="version.version_number", read_only=True)
    is_current = serializers.SerializerMethodField()
    report_study_accession = serializers.CharField(source="report.study.accession_number", read_only=True)
    patient_name = serializers.CharField(source="report.patient.full_name", read_only=True)

    class Meta:
        model = ReportDelivery
        fields = ["id", "report", "report_study_accession", "patient_name", "version", "version_number",
                  "is_current", "method", "recipient", "status", "notes", "created_at", "status_updated_at"]
        read_only_fields = ["id", "report", "version", "created_at", "status_updated_at"]

    def get_is_current(self, obj):
        return obj.report.released_version_id == obj.version_id


class AISuggestionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AISuggestion
        fields = ["id", "provider", "suggestion", "status", "reviewed_at", "created_at"]


class RadiologyReportSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    accession_number = serializers.CharField(source="study.accession_number", read_only=True)
    modality = serializers.CharField(source="study.modality", read_only=True)
    body_part = serializers.CharField(source="study.body_part", read_only=True)
    author_name = serializers.SerializerMethodField()
    current_version = serializers.SerializerMethodField()
    released_version_number = serializers.IntegerField(source="released_version.version_number",
                                                       read_only=True, default=None)
    has_unreleased_changes = serializers.SerializerMethodField()

    class Meta:
        model = RadiologyReport
        fields = ["id", "study", "patient", "patient_name", "patient_mrn", "accession_number", "modality",
                  "body_part", "template", "clinical_history", "technique", "comparison", "findings",
                  "impression", "recommendations", "structured_fields", "status", "pending_amendment_reason",
                  "ai_assisted", "author", "author_name", "current_version", "released_version_number",
                  "released_at", "has_unreleased_changes", "created_at", "updated_at"]
        read_only_fields = ["id", "patient", "status", "pending_amendment_reason", "ai_assisted", "author",
                            "released_at", "created_at", "updated_at"]

    def get_author_name(self, obj):
        return _name(obj.author)

    def get_current_version(self, obj):
        v = obj.latest_version
        return v.version_number if v else None

    def get_has_unreleased_changes(self, obj):
        v = obj.latest_version
        return bool(v) and obj.released_version_id != v.id

    def validate_template(self, v):
        if v not in REPORT_TEMPLATES:
            raise serializers.ValidationError("Unknown template.")
        return v

    def validate_study(self, s):
        if s.clinic_id != self.context["clinic"].id:
            raise serializers.ValidationError("Study not found.")
        if self.instance is None and hasattr(s, "report"):
            raise serializers.ValidationError("This study already has a report.")
        if self.instance is not None and s.pk != self.instance.study_id:
            raise serializers.ValidationError("A report's study cannot be changed.")
        return s

    def validate_structured_fields(self, v):
        if not isinstance(v, dict):
            raise serializers.ValidationError("Must be an object.")
        return v

    def validate(self, attrs):
        if self.instance and self.instance.status not in RadiologyReport.EDITABLE:
            raise serializers.ValidationError(
                "Signed reports cannot be edited. Start an amendment to make changes.")
        return attrs


class ReleasedOnlyReportSerializer(RadiologyReportSerializer):
    """What non-reporting clinicians see: the released version, never drafts."""

    def to_representation(self, obj):
        data = super().to_representation(obj)
        rv = obj.released_version
        for f in RadiologyReport.CONTENT_FIELDS:
            data[f] = rv.content.get(f) if rv else None
        data["pending_amendment_reason"] = ""
        data["status"] = RadiologyReport.Status.RELEASED if rv else data["status"]
        return data
