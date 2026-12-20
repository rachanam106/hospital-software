from django.db.models import Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import HasClinicMembership
from accounts.roles import Cap
from accounts.specialties import config_for_clinic
from accounts.tenancy import request_caps, request_membership


class DashboardView(APIView):
    """Role- and specialty-aware counters (FR-CONF-03). Each block is only
    computed when the user has the capability to see it."""

    permission_classes = [HasClinicMembership]

    def get(self, request):
        from billing.models import Bill, Payment
        from clinical.models import Investigation
        from radiology.models import ImagingStudy, RadiologyReport, ReportDelivery
        from scheduling.models import Appointment, Visit

        m = request_membership(request)
        clinic, caps, today = m.clinic, request_caps(request), timezone.localdate()
        out = {"specialty": config_for_clinic(clinic), "widgets": {}}
        w = out["widgets"]
        visits = Visit.objects.filter(clinic=clinic, visit_date=today)
        if caps & {Cap.FRONT_DESK, Cap.CLINICAL}:
            w["queue"] = {
                "waiting": visits.filter(status__in=["CHECKED_IN", "WAITING"]).count(),
                "in_consultation": visits.filter(status="IN_CONSULTATION").count(),
                "completed": visits.filter(status="COMPLETED").count(),
            }
            w["appointments_today"] = Appointment.objects.filter(clinic=clinic, scheduled_at__date=today).exclude(
                status="CANCELLED").count()
        if Cap.CLINICAL in caps:
            w["my_queue"] = visits.filter(doctor=request.user).exclude(status__in=["COMPLETED", "CANCELLED"]).count()
            w["pending_investigations"] = Investigation.objects.filter(
                clinic=clinic, status__in=["REQUESTED", "SCHEDULED", "IN_PROGRESS"]).count()
        if Cap.IMAGING_VIEW in caps:
            studies = ImagingStudy.objects.filter(clinic=clinic)
            w["imaging"] = {
                "awaiting_images": studies.filter(status="ORDERED").count(),
                "unreported": studies.filter(status__in=["ACQUIRED", "IN_REPORTING"]).count(),
            }
        if Cap.REPORT_AUTHOR in caps or Cap.REPORT_RELEASE in caps:
            reps = RadiologyReport.objects.filter(clinic=clinic)
            w["reports"] = {
                "drafts": reps.filter(status="DRAFT").count(),
                "amending": reps.filter(status="AMENDING").count(),
                "awaiting_release": reps.filter(status="SIGNED").count(),
            }
        if Cap.REPORT_DELIVER in caps or Cap.REPORT_AUTHOR in caps:
            w["pending_delivery"] = ReportDelivery.objects.filter(clinic=clinic, status__in=["PENDING", "SENT"]).count()
        if Cap.BILLING in caps:
            w["billing"] = {
                "collected_today": str(Payment.objects.filter(clinic=clinic, received_at__date=today)
                                       .aggregate(s=Sum("amount"))["s"] or 0),
                "unpaid_bills": Bill.objects.filter(clinic=clinic, status__in=["ISSUED", "PARTIALLY_PAID"]).count(),
            }
        if Cap.MANAGE_STAFF in caps:
            w["staff_count"] = clinic.memberships.filter(is_active=True).count()
        return Response(out)
