from datetime import date

from rest_framework import serializers

from .models import MedicalHistory, Patient


class PatientSerializer(serializers.ModelSerializer):
    age = serializers.SerializerMethodField()
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Patient
        fields = ["id", "mrn", "first_name", "last_name", "full_name", "date_of_birth", "age", "sex",
                  "phone", "email", "address", "guardian_name", "emergency_contact", "blood_group",
                  "created_at", "updated_at"]
        read_only_fields = ["id", "mrn", "created_at", "updated_at"]

    def get_age(self, obj):
        if not obj.date_of_birth:
            return None
        t = date.today()
        b = obj.date_of_birth
        return t.year - b.year - ((t.month, t.day) < (b.month, b.day))

    def validate_date_of_birth(self, v):
        if v and v > date.today():
            raise serializers.ValidationError("Date of birth cannot be in the future.")
        return v


class MedicalHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalHistory
        fields = ["allergies", "chronic_conditions", "past_medical_history", "past_surgical_history",
                  "family_history", "current_medications", "notes", "updated_at"]
        read_only_fields = ["updated_at"]
