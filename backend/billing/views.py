from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasCap, HasClinicMembership
from accounts.roles import Cap
from accounts.tenancy import request_membership
from accounts.viewsets import TenantModelViewSet
from audit.utils import audit
from common.pdf import H2, SMALL, Spacer, build_pdf, clinic_header, grid_table, kv_table, para

from .models import Bill, Payment, Service
from .serializers import BillSerializer, PaymentSerializer, ServiceSerializer


class ServiceViewSet(TenantModelViewSet):
    queryset = Service.objects.all()
    serializer_class = ServiceSerializer
    action_caps = {"list": {Cap.BILLING, Cap.FRONT_DESK}, "retrieve": {Cap.BILLING, Cap.FRONT_DESK},
                   "*": {Cap.MANAGE_CLINIC, Cap.BILLING}}

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("active") == "1":
            qs = qs.filter(is_active=True)
        return qs


class BillViewSet(TenantModelViewSet):
    queryset = Bill.objects.select_related("patient").prefetch_related("items", "payments")
    serializer_class = BillSerializer
    action_caps = {"*": {Cap.BILLING}}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("patient"):
            qs = qs.filter(patient_id=p["patient"])
        if p.get("status"):
            qs = qs.filter(status__in=p["status"].split(","))
        if p.get("visit"):
            qs = qs.filter(visit_id=p["visit"])
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, created_by=self.request.user)
        audit(self.request, "bill.create", obj)

    @action(detail=True, methods=["post"])
    def issue(self, request, pk=None):
        bill = self.get_object()
        if bill.status != Bill.Status.DRAFT:
            raise ValidationError("Only draft bills can be issued.")
        bill.status = Bill.Status.ISSUED
        bill.issued_at = timezone.now()
        bill.save(update_fields=["status", "issued_at"])
        bill.refresh_payment_status()
        audit(request, "bill.issue", bill, {"total": str(bill.total)})
        return Response(self.get_serializer(bill).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        bill = self.get_object()
        if bill.status == Bill.Status.CANCELLED:
            raise ValidationError("Already cancelled.")
        if bill.payments.exists():
            raise ValidationError("Bills with payments cannot be cancelled.")
        reason = (request.data.get("reason") or "").strip()
        if not reason:
            raise ValidationError({"reason": "Required."})
        bill.status = Bill.Status.CANCELLED
        bill.cancelled_reason = reason[:300]
        bill.save(update_fields=["status", "cancelled_reason"])
        audit(request, "bill.cancel", bill)
        return Response(self.get_serializer(bill).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def payments(self, request, pk=None):
        bill = Bill.objects.select_for_update().get(pk=self.get_object().pk)
        if bill.status in (Bill.Status.DRAFT, Bill.Status.CANCELLED):
            raise ValidationError("Issue the bill before recording payments.")
        s = PaymentSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if s.validated_data["amount"] > bill.balance:
            raise ValidationError({"amount": f"Exceeds the balance due ({bill.balance})."})
        if s.validated_data["method"] == Payment.Method.UPI and not s.validated_data.get("reference"):
            raise ValidationError({"reference": "UPI transaction reference is required."})
        pay = s.save(clinic=bill.clinic, bill=bill, received_by=request.user)
        bill.refresh_payment_status()
        audit(request, "payment.record", bill, {"payment_id": pay.id, "amount": str(pay.amount), "method": pay.method})
        return Response(self.get_serializer(bill).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        bill = self.get_object()
        p = bill.patient
        story = clinic_header(bill.clinic) + [
            para(f"Invoice {bill.bill_number}", H2),
            kv_table([("Patient", f"{p.full_name} ({p.mrn})"),
                      ("Date", timezone.localtime(bill.issued_at or bill.created_at).strftime("%d %b %Y")),
                      ("Status", bill.get_status_display())]),
            Spacer(1, 8),
            grid_table(["Item", "Qty", "Unit price", "Amount"],
                       [[i.description, i.quantity, f"{i.unit_price:.2f}", f"{i.amount:.2f}"] for i in bill.items.all()]),
            Spacer(1, 6),
            kv_table([("Subtotal", f"{bill.subtotal:.2f}"), ("Discount", f"{bill.discount:.2f}"),
                      ("Total", f"{bill.total:.2f}"), ("Paid", f"{bill.amount_paid:.2f}"),
                      ("Balance", f"{bill.balance:.2f}")]),
        ]
        if bill.payments.exists():
            story += [Spacer(1, 6), para("Payments", H2),
                      grid_table(["Date", "Method", "Reference", "Amount"],
                                 [[timezone.localtime(x.received_at).strftime("%d %b %Y %H:%M"), x.get_method_display(),
                                   x.reference, f"{x.amount:.2f}"] for x in bill.payments.all()])]
        story += [Spacer(1, 14), para("Demo system: synthetic data only.", SMALL)]
        resp = HttpResponse(build_pdf(story, bill.bill_number), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{bill.bill_number}.pdf"'
        return resp


def money(v) -> str:
    return f"{(v or Decimal('0')):.2f}"


class BillingSummaryView(APIView):
    """FR-BILL-07: totals by day range and payment method."""

    permission_classes = [HasClinicMembership, HasCap(Cap.BILLING)]

    def get(self, request):
        clinic = request_membership(request).clinic
        today = timezone.localdate()
        start = parse_date(request.query_params.get("from", "") or "") or today - timedelta(days=29)
        end = parse_date(request.query_params.get("to", "") or "") or today
        pays = Payment.objects.filter(clinic=clinic, received_at__date__gte=start, received_at__date__lte=end)
        by_method = {r["method"]: money(r["total"]) for r in pays.values("method").annotate(total=Sum("amount"))}
        by_day = [{"date": str(r["received_at__date"]), "total": money(r["total"])}
                  for r in pays.values("received_at__date").annotate(total=Sum("amount")).order_by("received_at__date")]
        bills = Bill.objects.filter(clinic=clinic, created_at__date__gte=start, created_at__date__lte=end)
        outstanding = sum((b.balance for b in Bill.objects.filter(
            clinic=clinic, status__in=[Bill.Status.ISSUED, Bill.Status.PARTIALLY_PAID]).prefetch_related("items", "payments")),
            Decimal("0"))
        return Response({
            "from": str(start), "to": str(end),
            "collected": money(pays.aggregate(s=Sum("amount"))["s"]),
            "collected_today": money(Payment.objects.filter(clinic=clinic, received_at__date=today)
                                     .aggregate(s=Sum("amount"))["s"]),
            "by_method": by_method,
            "by_day": by_day,
            "bills_by_status": {r["status"]: r["n"] for r in bills.values("status").annotate(n=Count("id"))},
            "outstanding": money(outstanding),
        })
