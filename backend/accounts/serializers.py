from django.contrib.auth import password_validation
from django.db import transaction
from rest_framework import serializers

from .models import Branch, Clinic, Membership, User
from .roles import Role, caps_for_roles
from .specialties import SPECIALTIES, config_for_clinic


class ClinicSerializer(serializers.ModelSerializer):
    specialty_label = serializers.CharField(source="get_specialty_display", read_only=True)

    class Meta:
        model = Clinic
        fields = ["id", "name", "specialty", "specialty_label", "address", "phone", "email",
                  "registration_number", "settings", "setup_completed", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_specialty(self, value):
        if value not in SPECIALTIES:
            raise serializers.ValidationError("Unknown specialty.")
        return value

    def validate_settings(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Settings must be an object.")
        return value


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "name", "address", "is_active"]


class MeSerializer(serializers.Serializer):
    """Current user, active clinic, roles and effective capabilities (FR-AUTH-07)."""

    def to_representation(self, instance):
        user, membership, memberships = instance
        data = {
            "id": user.id,
            "username": user.username,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email": user.email,
            "must_change_password": user.must_change_password,
            "clinic": None,
            "roles": [],
            "capabilities": [],
            "specialty_config": None,
            "clinics": [{"id": m.clinic_id, "name": m.clinic.name, "roles": m.roles} for m in memberships],
        }
        if membership:
            data["clinic"] = ClinicSerializer(membership.clinic).data
            data["roles"] = membership.roles
            data["capabilities"] = sorted(caps_for_roles(membership.roles))
            data["specialty_config"] = config_for_clinic(membership.clinic)
        return data


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        user = self.context["request"].user
        if not user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Incorrect password."})
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError({"new_password": "Choose a different password."})
        password_validation.validate_password(attrs["new_password"], user)
        return attrs


class StaffSerializer(serializers.ModelSerializer):
    """A clinic staff member = User + Membership in the current clinic."""

    username = serializers.CharField(source="user.username")
    first_name = serializers.CharField(source="user.first_name", required=False, allow_blank=True)
    last_name = serializers.CharField(source="user.last_name", required=False, allow_blank=True)
    email = serializers.EmailField(source="user.email", required=False, allow_blank=True)
    phone = serializers.CharField(source="user.phone", required=False, allow_blank=True)
    temporary_password = serializers.CharField(write_only=True, required=False, trim_whitespace=False)
    must_change_password = serializers.BooleanField(source="user.must_change_password", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "username", "first_name", "last_name", "email", "phone", "roles",
                  "department", "specialization", "is_active", "temporary_password",
                  "must_change_password", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_roles(self, value):
        if not value or not isinstance(value, list):
            raise serializers.ValidationError("At least one role is required.")
        valid = set(Role.values)
        bad = [r for r in value if r not in valid]
        if bad:
            raise serializers.ValidationError(f"Unknown roles: {bad}")
        request = self.context["request"]
        from .tenancy import request_membership
        me = request_membership(request)
        if Role.OWNER in value and not me.has_role(Role.OWNER):
            raise serializers.ValidationError("Only an owner can grant the OWNER role.")
        return sorted(set(value))

    def validate(self, attrs):
        if self.instance is None:
            username = attrs.get("user", {}).get("username")
            if User.objects.filter(username__iexact=username).exists():
                raise serializers.ValidationError({"username": "Username already taken."})
            pwd = attrs.get("temporary_password")
            if not pwd:
                raise serializers.ValidationError({"temporary_password": "Required for new staff."})
            password_validation.validate_password(pwd)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        user_data = validated_data.pop("user")
        pwd = validated_data.pop("temporary_password")
        user = User(**user_data, must_change_password=True)
        user.set_password(pwd)
        user.save()
        return Membership.objects.create(user=user, **validated_data)

    @transaction.atomic
    def update(self, instance, validated_data):
        user_data = validated_data.pop("user", {})
        user_data.pop("username", None)  # usernames are immutable
        pwd = validated_data.pop("temporary_password", None)
        user = instance.user
        for k, v in user_data.items():
            setattr(user, k, v)
        if pwd:
            password_validation.validate_password(pwd, user)
            user.set_password(pwd)
            user.must_change_password = True
        user.save()
        return super().update(instance, validated_data)
