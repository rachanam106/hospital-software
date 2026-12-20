from django.db.models import Q
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.roles import Cap
from accounts.tenancy import has_cap
from accounts.viewsets import TenantModelViewSet
from audit.utils import audit

from .models import MedicalHistory, Patient
from .serializers import MedicalHistorySerializer, PatientSerializer


class PatientViewSet(TenantModelViewSet):
    """Demographics are visible to front desk, billing and clinicians.
    /history/ and /record/ are clinical-only (FR-PAT-06, FR-PAT-08)."""

    queryset = Patient.objects.all()
    serializer_class = PatientSerializer
    action_caps = {
        "list": {Cap.VIEW_DEMOGRAPHICS},
        "retrieve": {Cap.VIEW_DEMOGRAPHICS},
        "create": {Cap.FRONT_DESK, Cap.CLINICAL},
        "update": {Cap.FRONT_DESK, Cap.CLINICAL},
        "partial_update": {Cap.FRONT_DESK, Cap.CLINICAL},
        "destroy": {Cap.MANAGE_CLINIC},
        "history": {Cap.CLINICAL},
        "record": {Cap.CLINICAL},
    }

    def get_queryset(self):
        qs = super().get_queryset()
        q = self.request.query_params.get("search", "").strip()
        if q:
            # FR-PAT-03: search by permitted demographics only.
            parts = q.split()
            cond = Q(mrn__iexact=q) | Q(phone__icontains=q)
            name_q = Q()
            for p in parts:
                name_q &= Q(first_name__icontains=p) | Q(last_name__icontains=p)
            qs = qs.filter(cond | name_q)
        return qs

    def retrieve(self, request, *args, **kwargs):
        resp = super().retrieve(request, *args, **kwargs)
        audit(request, "patient.view", self.get_object())
        return resp

    @action(detail=True, methods=["get", "put", "patch"])
    def history(self, request, pk=None):
        patient = self.get_object()
        hist, _ = MedicalHistory.objects.get_or_create(patient=patient, defaults={"clinic": patient.clinic})
        if request.method == "GET":
            audit(request, "patient.history.view", patient)
            return Response(MedicalHistorySerializer(hist).data)
        s = MedicalHistorySerializer(hist, data=request.data, partial=request.method == "PATCH")
        s.is_valid(raise_exception=True)
        s.save(updated_by=request.user)
        audit(request, "patient.history.update", patient, {"fields": sorted(s.validated_data)})
        return Response(s.data)

    @action(detail=True, methods=["get"])
    def record(self, request, pk=None):
        """Longitudinal EMR view: history + visits + consultations + prescriptions +
        investigations + imaging + released reports (FR-PAT-07)."""
        from clinical.serializers import (ConsultationSerializer, InvestigationSerializer,
                                          PrescriptionSerializer)
        from radiology.serializers import ImagingStudyListSerializer
        from scheduling.serializers import VisitSerializer

        if not has_cap(request, Cap.CLINICAL):
            raise PermissionDenied()
        p = self.get_object()
        hist = getattr(p, "medical_history", None)
        ctx = self.get_serializer_context()
        data = {
            "patient": PatientSerializer(p, context=ctx).data,
            "history": MedicalHistorySerializer(hist).data if hist else None,
            "visits": VisitSerializer(p.visits.order_by("-created_at")[:100], many=True, context=ctx).data,
            "consultations": ConsultationSerializer(p.consultations.order_by("-created_at")[:100], many=True, context=ctx).data,
            "prescriptions": PrescriptionSerializer(p.prescriptions.order_by("-created_at")[:100], many=True, context=ctx).data,
            "investigations": InvestigationSerializer(p.investigations.order_by("-created_at")[:100], many=True, context=ctx).data,
            "imaging_studies": ImagingStudyListSerializer(p.imaging_studies.order_by("-created_at")[:100], many=True, context=ctx).data,
        }
        audit(request, "patient.record.view", p)
        return Response(data)
