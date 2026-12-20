from django.conf import settings
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from accounts import views as acc
from audit.views import AuditEventViewSet
from billing import views as bill
from clinical import views as clin
from dashboard.views import DashboardView
from patients.views import PatientViewSet
from radiology import views as rad
from scheduling import views as sched

router = DefaultRouter()
router.register("staff", acc.StaffViewSet, basename="staff")
router.register("branches", acc.BranchViewSet, basename="branch")
router.register("patients", PatientViewSet, basename="patient")
router.register("appointments", sched.AppointmentViewSet, basename="appointment")
router.register("visits", sched.VisitViewSet, basename="visit")
router.register("consultations", clin.ConsultationViewSet, basename="consultation")
router.register("prescriptions", clin.PrescriptionViewSet, basename="prescription")
router.register("investigations", clin.InvestigationViewSet, basename="investigation")
router.register("radiology/studies", rad.ImagingStudyViewSet, basename="imaging-study")
router.register("radiology/reports", rad.RadiologyReportViewSet, basename="radiology-report")
router.register("radiology/deliveries", rad.ReportDeliveryViewSet, basename="report-delivery")
router.register("billing/services", bill.ServiceViewSet, basename="service")
router.register("billing/bills", bill.BillViewSet, basename="bill")
router.register("audit-events", AuditEventViewSet, basename="audit-event")

api_v1 = [
    path("auth/csrf/", acc.CsrfView.as_view()),
    path("auth/login/", acc.LoginView.as_view()),
    path("auth/logout/", acc.LogoutView.as_view()),
    path("auth/me/", acc.MeView.as_view()),
    path("auth/change-password/", acc.ChangePasswordView.as_view()),
    path("auth/switch-clinic/", acc.SwitchClinicView.as_view()),
    path("clinic/", acc.CurrentClinicView.as_view()),
    path("specialties/", acc.SpecialtyListView.as_view()),
    path("dashboard/", DashboardView.as_view()),
    path("radiology/templates/", rad.TemplateListView.as_view()),
    path("radiology/instances/<int:pk>/<str:kind>/", rad.ImagingInstanceFileView.as_view()),
    path("billing/summary/", bill.BillingSummaryView.as_view()),
    path("", include(router.urls)),
]


def health(_request):
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("api/v1/", include(api_v1)),
    path("healthz/", health),
]
if settings.DEBUG or getattr(settings, "ENABLE_ADMIN", False):
    urlpatterns.append(path("django-admin/", admin.site.urls))
