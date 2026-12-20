from decimal import Decimal

from django.db import transaction
from rest_framework import serializers

from scheduling.serializers import _validate_tenant_patient

from .models import Bill, BillItem, Payment, Service


class ServiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Service
        fields = ["id", "code", "name", "category", "price", "is_active"]

    def validate_price(self, v):
        if v < 0:
            raise serializers.ValidationError("Price cannot be negative.")
        return v


class BillItemSerializer(serializers.ModelSerializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    description = serializers.CharField(required=False, allow_blank=True)
    unit_price = serializers.DecimalField(max_digits=10, decimal_places=2, required=False)

    class Meta:
        model = BillItem
        fields = ["id", "service", "description", "quantity", "unit_price", "amount"]

    def validate(self, attrs):
        svc = attrs.get("service")
        if svc is not None:
            if svc.clinic_id != self.context["clinic"].id:
                raise serializers.ValidationError({"service": "Unknown service."})
            attrs.setdefault("description", svc.name)
            if attrs.get("unit_price") is None:
                attrs["unit_price"] = svc.price
        if not attrs.get("description"):
            raise serializers.ValidationError({"description": "Required."})
        if attrs.get("unit_price") is None or attrs["unit_price"] < 0:
            raise serializers.ValidationError({"unit_price": "A non-negative price is required."})
        return attrs


class PaymentSerializer(serializers.ModelSerializer):
    received_by_name = serializers.SerializerMethodField()
    bill_number = serializers.CharField(source="bill.bill_number", read_only=True)

    class Meta:
        model = Payment
        fields = ["id", "bill", "bill_number", "amount", "method", "reference", "received_by_name", "received_at"]
        read_only_fields = ["id", "bill", "received_at"]

    def get_received_by_name(self, obj):
        u = obj.received_by
        return (u.get_full_name() or u.username) if u else None

    def validate_amount(self, v):
        if v <= 0:
            raise serializers.ValidationError("Amount must be positive.")
        return v


class BillSerializer(serializers.ModelSerializer):
    items = BillItemSerializer(many=True)
    payments = PaymentSerializer(many=True, read_only=True)
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    patient_mrn = serializers.CharField(source="patient.mrn", read_only=True)
    subtotal = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    total = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    amount_paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Bill
        fields = ["id", "bill_number", "patient", "patient_name", "patient_mrn", "visit", "status", "items",
                  "discount", "subtotal", "total", "amount_paid", "balance", "notes", "payments",
                  "created_at", "issued_at", "cancelled_reason"]
        read_only_fields = ["id", "bill_number", "status", "created_at", "issued_at", "cancelled_reason"]

    def validate_patient(self, p):
        return _validate_tenant_patient(self.context, p)

    def validate(self, attrs):
        if self.instance and self.instance.status != Bill.Status.DRAFT:
            raise serializers.ValidationError("Only draft bills can be edited.")
        v = attrs.get("visit")
        patient = attrs.get("patient") or (self.instance.patient if self.instance else None)
        if v and (v.clinic_id != self.context["clinic"].id or v.patient_id != patient.id):
            raise serializers.ValidationError({"visit": "Visit does not belong to this patient."})
        if "items" in attrs and not attrs["items"]:
            raise serializers.ValidationError({"items": "Add at least one item."})
        if attrs.get("discount", Decimal("0")) < 0:
            raise serializers.ValidationError({"discount": "Cannot be negative."})
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        items = validated_data.pop("items")
        bill = Bill.objects.create(**validated_data)
        BillItem.objects.bulk_create([BillItem(bill=bill, **i) for i in items])
        return bill

    @transaction.atomic
    def update(self, instance, validated_data):
        items = validated_data.pop("items", None)
        instance = super().update(instance, validated_data)
        if items is not None:
            instance.items.all().delete()
            BillItem.objects.bulk_create([BillItem(bill=instance, **i) for i in items])
        return instance
