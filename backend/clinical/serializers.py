from django.db import transaction
from rest_framework import serializers

from scheduling.serializers import _validate_tenant_patient

from .models import Consultation, Investigation, Prescription, PrescriptionItem


class ConsultationSerializer(serializers.ModelSerializer):
    doctor_name = serializers.SerializerMethodField()
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)

    class Meta:
        model = Consultation
        fields = ["id", "patient", "patient_name", "visit", "doctor", "doctor_name", "specialty",
                  "chief_complaint", "history_of_present_illness", "observations", "clinical_notes",
                  "diagnosis", "plan", "follow_up_date", "status", "finalized_at", "created_at", "updated_at"]
        read_only_fields = ["id", "doctor", "specialty", "status", "finalized_at", "created_at", "updated_at"]

    def get_doctor_name(self, obj):
        return obj.doctor.get_full_name() or obj.doctor.username

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate(self, attrs):
        visit = attrs.get("visit")
        patient = attrs.get("patient") or (self.instance.patient if self.instance else None)
        if visit is not None:
            if visit.clinic_id != self.context["clinic"].id or visit.patient_id != patient.id:
                raise serializers.ValidationError({"visit": "Visit does not belong to this patient."})
            existing = getattr(visit, "consultation", None)
            if existing and (not self.instance or existing.pk != self.instance.pk):
                raise serializers.ValidationError({"visit": "This visit already has a consultation."})
        if self.instance and self.instance.status == Consultation.Status.FINAL:
            raise serializers.ValidationError("Finalized consultations cannot be edited.")
        if not isinstance(attrs.get("observations", {}), dict):
            raise serializers.ValidationError({"observations": "Must be an object."})
        return attrs


class PrescriptionItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrescriptionItem
        fields = ["id", "medicine", "dosage", "route", "frequency", "duration", "instructions"]


class PrescriptionSerializer(serializers.ModelSerializer):
    items = PrescriptionItemSerializer(many=True)
    doctor_name = serializers.SerializerMethodField()
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)

    class Meta:
        model = Prescription
        fields = ["id", "patient", "patient_name", "consultation", "doctor", "doctor_name", "notes",
                  "advice", "items", "created_at"]
        read_only_fields = ["id", "doctor", "created_at"]

    def get_doctor_name(self, obj):
        return obj.doctor.get_full_name() or obj.doctor.username

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate(self, attrs):
        c = attrs.get("consultation")
        if c and (c.clinic_id != self.context["clinic"].id or c.patient_id != attrs["patient"].id):
            raise serializers.ValidationError({"consultation": "Consultation does not belong to this patient."})
        if not attrs.get("items"):
            raise serializers.ValidationError({"items": "Add at least one medicine."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items")
        rx = Prescription.objects.create(**validated_data)
        PrescriptionItem.objects.bulk_create([PrescriptionItem(prescription=rx, **i) for i in items])
        return rx


class InvestigationSerializer(serializers.ModelSerializer):
    requested_by_name = serializers.SerializerMethodField()
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    imaging_study_id = serializers.SerializerMethodField()

    class Meta:
        model = Investigation
        fields = ["id", "patient", "patient_name", "patient_mrn", "consultation", "requested_by",
                  "requested_by_name", "category", "test_name", "modality", "body_part",
                  "clinical_indication", "priority", "status", "result_text", "result_recorded_at",
                  "imaging_study_id", "created_at", "updated_at"]
        read_only_fields = ["id", "requested_by", "status", "result_text", "result_recorded_at",
                            "created_at", "updated_at"]

    def get_requested_by_name(self, obj):
        return obj.requested_by.get_full_name() or obj.requested_by.username

    def get_imaging_study_id(self, obj):
        s = obj.imaging_studies.order_by("id").first() if obj.pk else None
        return s.id if s else None

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate(self, attrs):
        c = attrs.get("consultation")
        patient = attrs.get("patient") or (self.instance.patient if self.instance else None)
        if c and (c.clinic_id != self.context["clinic"].id or c.patient_id != patient.id):
            raise serializers.ValidationError({"consultation": "Consultation does not belong to this patient."})
        return attrs
