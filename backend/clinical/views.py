from django.http import HttpResponse
from django.utils import timezone
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from accounts.roles import Cap
from accounts.viewsets import TenantModelViewSet
from audit.utils import audit
from common.pdf import Spacer, build_pdf, clinic_header, grid_table, kv_table, para, H2, SMALL

from .models import Consultation, Investigation, Prescription
from .serializers import ConsultationSerializer, InvestigationSerializer, PrescriptionSerializer


def _filter_patient(qs, request):
    p = request.query_params.get("patient")
    return qs.filter(patient_id=p) if p else qs


class ConsultationViewSet(TenantModelViewSet):
    queryset = Consultation.objects.select_related("patient", "doctor").all()
    serializer_class = ConsultationSerializer
    action_caps = {"*": {Cap.CLINICAL}}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = _filter_patient(super().get_queryset(), self.request)
        if v := self.request.query_params.get("visit"):
            qs = qs.filter(visit_id=v)
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, doctor=self.request.user, specialty=self.clinic.specialty)
        audit(self.request, "consultation.create", obj, {"patient_id": obj.patient_id})

    @action(detail=True, methods=["post"])
    def finalize(self, request, pk=None):
        c = self.get_object()
        if c.status == Consultation.Status.FINAL:
            raise ValidationError("Already finalized.")
        if c.doctor_id != request.user.id:
            raise ValidationError("Only the consulting doctor can finalize this consultation.")
        c.status = Consultation.Status.FINAL
        c.finalized_at = timezone.now()
        c.save(update_fields=["status", "finalized_at", "updated_at"])
        audit(request, "consultation.finalize", c)
        return Response(self.get_serializer(c).data)


class PrescriptionViewSet(TenantModelViewSet):
    queryset = Prescription.objects.select_related("patient", "doctor").prefetch_related("items")
    serializer_class = PrescriptionSerializer
    action_caps = {"*": {Cap.CLINICAL}}
    http_method_names = ["get", "post", "head", "options"]  # prescriptions are immutable once issued

    def get_queryset(self):
        return _filter_patient(super().get_queryset(), self.request)

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, doctor=self.request.user)
        audit(self.request, "prescription.create", obj, {"patient_id": obj.patient_id})

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        rx = self.get_object()
        p = rx.patient
        story = clinic_header(rx.clinic) + [
            para("Prescription", H2),
            kv_table([("Patient", f"{p.full_name} ({p.mrn})"), ("Sex / DOB", f"{p.get_sex_display()} / {p.date_of_birth or '-'}"),
                      ("Doctor", rx.doctor.get_full_name() or rx.doctor.username),
                      ("Date", timezone.localtime(rx.created_at).strftime("%d %b %Y %H:%M"))]),
            Spacer(1, 8),
            grid_table(["Medicine", "Dosage", "Route", "Frequency", "Duration", "Instructions"],
                       [[i.medicine, i.dosage, i.route, i.frequency, i.duration, i.instructions] for i in rx.items.all()]),
            Spacer(1, 8),
        ]
        if rx.advice:
            story += [para("Advice", H2), para(rx.advice)]
        if rx.notes:
            story += [para("Notes", H2), para(rx.notes)]
        story += [Spacer(1, 20), para("Generated electronically. Demo system: synthetic data only.", SMALL)]
        audit(request, "prescription.pdf", rx)
        resp = HttpResponse(build_pdf(story, f"Prescription {rx.id}"), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="prescription-{rx.id}.pdf"'
        return resp


class InvestigationViewSet(TenantModelViewSet):
    queryset = Investigation.objects.select_related("patient", "requested_by").all()
    serializer_class = InvestigationSerializer
    action_caps = {"*": {Cap.CLINICAL}}
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        qs = _filter_patient(super().get_queryset(), self.request)
        p = self.request.query_params
        if p.get("category"):
            qs = qs.filter(category=p["category"])
        if p.get("status"):
            qs = qs.filter(status=p["status"])
        return qs

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic, requested_by=self.request.user)
        audit(self.request, "investigation.request", obj, {"patient_id": obj.patient_id})

    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        inv = self.get_object()
        new = request.data.get("status")
        if new not in Investigation.Status.values:
            raise ValidationError({"status": "Invalid status."})
        if inv.status in (Investigation.Status.COMPLETED, Investigation.Status.CANCELLED):
            raise ValidationError({"status": "Investigation is closed."})
        old, inv.status = inv.status, new
        inv.save(update_fields=["status", "updated_at"])
        audit(request, "investigation.status", inv, {"from": old, "to": new})
        return Response(self.get_serializer(inv).data)

    @action(detail=True, methods=["post"])
    def result(self, request, pk=None):
        """Record a (lab/other) result. Imaging results come from radiology reports."""
        inv = self.get_object()
        text = (request.data.get("result_text") or "").strip()
        if not text:
            raise ValidationError({"result_text": "Required."})
        inv.result_text = text
        inv.result_recorded_by = request.user
        inv.result_recorded_at = timezone.now()
        inv.status = Investigation.Status.COMPLETED
        inv.save()
        audit(request, "investigation.result", inv)
        return Response(self.get_serializer(inv).data)
