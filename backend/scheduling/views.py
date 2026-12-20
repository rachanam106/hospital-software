from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.roles import Cap
from accounts.viewsets import TenantModelViewSet
from audit.utils import audit

from .models import Appointment, Visit
from .serializers import AppointmentSerializer, VisitSerializer


class AppointmentViewSet(TenantModelViewSet):
    queryset = Appointment.objects.select_related("patient", "doctor").all()
    serializer_class = AppointmentSerializer
    action_caps = {
        "list": {Cap.FRONT_DESK, Cap.CLINICAL},
        "retrieve": {Cap.FRONT_DESK, Cap.CLINICAL},
        "*": {Cap.FRONT_DESK},
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if d := parse_date(p.get("date", "") or ""):
            qs = qs.filter(scheduled_at__date=d)
        if p.get("doctor"):
            qs = qs.filter(doctor_id=p["doctor"])
        if p.get("patient"):
            qs = qs.filter(patient_id=p["patient"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        if p.get("mine") == "1":
            qs = qs.filter(doctor=self.request.user)
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, created_by=self.request.user)
        audit(self.request, "appointment.create", obj)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        appt = self.get_object()
        if appt.status != Appointment.Status.SCHEDULED:
            raise ValidationError("Only scheduled appointments can be cancelled.")
        appt.status = Appointment.Status.CANCELLED
        appt.save(update_fields=["status"])
        audit(request, "appointment.cancel", appt)
        return Response(self.get_serializer(appt).data)

    @action(detail=True, methods=["post"], url_path="no-show")
    def no_show(self, request, pk=None):
        appt = self.get_object()
        if appt.status != Appointment.Status.SCHEDULED:
            raise ValidationError("Only scheduled appointments can be marked no-show.")
        appt.status = Appointment.Status.NO_SHOW
        appt.save(update_fields=["status"])
        audit(request, "appointment.no_show", appt)
        return Response(self.get_serializer(appt).data)

    @action(detail=True, methods=["post"], url_path="check-in")
    @transaction.atomic
    def check_in(self, request, pk=None):
        """Arrival: creates the Visit and puts the patient in the queue."""
        appt = self.get_object()
        if appt.status != Appointment.Status.SCHEDULED:
            raise ValidationError("Appointment is not in a schedulable state.")
        visit = Visit.objects.create(
            clinic=appt.clinic, patient=appt.patient, doctor=appt.doctor, appointment=appt,
            visit_type=Visit.Type.APPOINTMENT, status=Visit.Status.WAITING, created_by=request.user)
        appt.status = Appointment.Status.CHECKED_IN
        appt.save(update_fields=["status"])
        audit(request, "appointment.check_in", appt, {"visit_id": visit.id})
        return Response(VisitSerializer(visit, context=self.get_serializer_context()).data,
                        status=status.HTTP_201_CREATED)


class VisitViewSet(TenantModelViewSet):
    """Queue. Create = walk-in registration (FR-APT-02)."""

    queryset = Visit.objects.select_related("patient", "doctor").all()
    serializer_class = VisitSerializer
    action_caps = {
        "list": {Cap.FRONT_DESK, Cap.CLINICAL, Cap.BILLING},
        "retrieve": {Cap.FRONT_DESK, Cap.CLINICAL, Cap.BILLING},
        "set_status": {Cap.FRONT_DESK, Cap.CLINICAL},
        "*": {Cap.FRONT_DESK},
    }
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("date") == "today":
            qs = qs.filter(visit_date=timezone.localdate())
        elif d := parse_date(p.get("date", "") or ""):
            qs = qs.filter(visit_date=d)
        if p.get("doctor"):
            qs = qs.filter(doctor_id=p["doctor"])
        if p.get("mine") == "1":
            qs = qs.filter(doctor=self.request.user)
        if p.get("patient"):
            qs = qs.filter(patient_id=p["patient"])
        if p.get("active") == "1":
            qs = qs.exclude(status__in=[Visit.Status.COMPLETED, Visit.Status.CANCELLED])
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, created_by=self.request.user,
                              visit_type=Visit.Type.WALK_IN, status=Visit.Status.WAITING)
        audit(self.request, "visit.walk_in", obj)

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        visit = self.get_object()
        new = request.data.get("status")
        if new not in Visit.Status.values:
            raise ValidationError({"status": "Invalid status."})
        if new not in Visit.TRANSITIONS[visit.status]:
            raise ValidationError({"status": f"Cannot move from {visit.status} to {new}."})
        now = timezone.now()
        old = visit.status
        visit.status = new
        if new == Visit.Status.IN_CONSULTATION and not visit.consultation_started_at:
            visit.consultation_started_at = now
        if new == Visit.Status.COMPLETED:
            visit.completed_at = now
            if visit.appointment_id:
                visit.appointment.status = visit.appointment.Status.COMPLETED
                visit.appointment.save(update_fields=["status"])
        visit.save()
        audit(request, "visit.status", visit, {"from": old, "to": new})
        return Response(self.get_serializer(visit).data)
