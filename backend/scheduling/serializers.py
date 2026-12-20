from rest_framework import serializers

from accounts.models import Membership
from accounts.roles import Role
from patients.models import Patient

from .models import Appointment, Visit


def _validate_tenant_patient(ctx, patient):
    if patient.clinic_id != ctx["clinic"].id:
        raise serializers.ValidationError("Patient not found.")
    return patient


def _validate_doctor(ctx, user):
    m = Membership.objects.filter(user=user, clinic=ctx["clinic"], is_active=True).first()
    if not m or not m.has_role(Role.DOCTOR, Role.RADIOLOGIST):
        raise serializers.ValidationError("Not a doctor in this clinic.")
    return user


class AppointmentSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    doctor_name = serializers.SerializerMethodField()
    visit_id = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = ["id", "patient", "patient_name", "patient_mrn", "doctor", "doctor_name", "scheduled_at",
                  "duration_minutes", "status", "booking_notes", "visit_id", "created_at"]
        read_only_fields = ["id", "status", "created_at"]

    def get_doctor_name(self, obj):
        return obj.doctor.get_full_name() or obj.doctor.username

    def get_visit_id(self, obj):
        v = getattr(obj, "visit", None)
        return v.id if v else None

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate_doctor(self, d):
        return _validate_doctor(self.context, d)


class VisitSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    doctor_name = serializers.SerializerMethodField()
    has_consultation = serializers.SerializerMethodField()

    class Meta:
        model = Visit
        fields = ["id", "patient", "patient_name", "patient_mrn", "doctor", "doctor_name", "appointment",
                  "visit_type", "status", "visit_date", "queue_number", "checked_in_at",
                  "consultation_started_at", "completed_at", "has_consultation", "created_at"]
        read_only_fields = ["id", "appointment", "status", "queue_number", "checked_in_at",
                            "consultation_started_at", "completed_at", "created_at", "visit_date"]

    def get_doctor_name(self, obj):
        return obj.doctor.get_full_name() or obj.doctor.username

    def get_has_consultation(self, obj):
        return hasattr(obj, "consultation")

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate_doctor(self, d):
        return _validate_doctor(self.context, d)
