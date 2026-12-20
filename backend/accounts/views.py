from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.utils import audit

from .models import Branch, Membership
from .permissions import HasCap, HasClinicMembership
from .roles import Cap, Role
from .serializers import (BranchSerializer, ChangePasswordSerializer, ClinicSerializer,
                          LoginSerializer, MeSerializer, StaffSerializer)
from .specialties import SPECIALTIES
from .tenancy import SESSION_CLINIC_KEY, request_membership
from .viewsets import TenantModelViewSet


def _me_payload(request):
    memberships = list(
        Membership.objects.select_related("clinic")
        .filter(user=request.user, is_active=True, clinic__is_active=True)
        .order_by("id")
    )
    m = request_membership(request, required=False)
    return MeSerializer((request.user, m, memberships)).data


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    """GET sets the csrftoken cookie; the SPA calls this before login."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"detail": "CSRF cookie set."})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    """CSRF is enforced on login too (DRF only enforces it for logged-in users)."""

    permission_classes = [AllowAny]

    def post(self, request):
        s = LoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = authenticate(request, username=s.validated_data["username"],
                            password=s.validated_data["password"])
        if user is None:
            audit(request, "auth.login_failed", details={"username": s.validated_data["username"][:150]})
            return Response({"detail": "Invalid username or password."}, status=status.HTTP_400_BAD_REQUEST)
        login(request, user)
        first = Membership.objects.filter(user=user, is_active=True, clinic__is_active=True).order_by("id").first()
        if first:
            request.session[SESSION_CLINIC_KEY] = first.clinic_id
        audit(request, "auth.login", user, user=user, clinic=first.clinic if first else None)
        return Response(_me_payload(request))


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]
    allow_during_password_change = True

    def post(self, request):
        audit(request, "auth.logout", request.user)
        logout(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    allow_during_password_change = True

    def get(self, request):
        return Response(_me_payload(request))


class ChangePasswordView(APIView):
    allow_during_password_change = True

    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        user = request.user
        user.set_password(s.validated_data["new_password"])
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        update_session_auth_hash(request, user)  # keep this session, invalidate others
        audit(request, "auth.password_changed", user)
        return Response(_me_payload(request))


class SwitchClinicView(APIView):
    def post(self, request):
        clinic_id = request.data.get("clinic_id")
        m = Membership.objects.filter(user=request.user, clinic_id=clinic_id, is_active=True,
                                      clinic__is_active=True).first()
        if not m:
            return Response({"detail": "Not a member of that clinic."}, status=status.HTTP_403_FORBIDDEN)
        request.session[SESSION_CLINIC_KEY] = m.clinic_id
        if hasattr(request._request, "_cached_membership"):
            delattr(request._request, "_cached_membership")
        audit(request, "auth.switch_clinic", m.clinic, clinic=m.clinic)
        return Response(_me_payload(request))


class SpecialtyListView(APIView):
    def get(self, request):
        return Response([{"key": k, **v} for k, v in SPECIALTIES.items()])


class CurrentClinicView(APIView):
    """GET: any member. PATCH: MANAGE_CLINIC (FR-TEN-04, FR-CONF-02/04)."""

    permission_classes = [IsAuthenticated, HasClinicMembership]

    def get_permissions(self):
        perms = super().get_permissions()
        if self.request.method not in ("GET", "HEAD", "OPTIONS"):
            perms.append(HasCap(Cap.MANAGE_CLINIC)())
        return perms

    def get(self, request):
        return Response(ClinicSerializer(request_membership(request).clinic).data)

    def patch(self, request):
        clinic = request_membership(request).clinic
        s = ClinicSerializer(clinic, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        audit(request, "clinic.update", clinic, {"fields": sorted(s.validated_data.keys())})
        return Response(s.data)


class StaffViewSet(TenantModelViewSet):
    queryset = Membership.objects.select_related("user").order_by("id")
    serializer_class = StaffSerializer
    action_caps = {"*": {Cap.MANAGE_STAFF}, "doctors": {Cap.FRONT_DESK, Cap.CLINICAL, Cap.MANAGE_STAFF, Cap.BILLING}}
    audit_object_type = "Membership"
    http_method_names = ["get", "post", "patch", "head", "options"]  # deactivate instead of delete

    def perform_update(self, serializer):
        target = serializer.instance
        me = self.membership
        if target.has_role(Role.OWNER) and not me.has_role(Role.OWNER):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Only an owner can modify an owner account.")
        if target.pk == me.pk and serializer.validated_data.get("is_active") is False:
            from rest_framework.exceptions import ValidationError
            raise ValidationError({"is_active": "You cannot deactivate yourself."})
        super().perform_update(serializer)

    @action(detail=False, methods=["get"])
    def doctors(self, request):
        """Minimal list of clinicians for appointment booking (no PII beyond name)."""
        qs = [m for m in self.get_queryset().filter(is_active=True)
              if m.has_role(Role.DOCTOR, Role.RADIOLOGIST)]
        return Response([
            {"id": m.user_id, "name": m.user.get_full_name() or m.user.username,
             "roles": m.roles, "specialization": m.specialization}
            for m in qs
        ])


class BranchViewSet(TenantModelViewSet):
    queryset = Branch.objects.order_by("id")
    serializer_class = BranchSerializer
    action_caps = {"list": {Cap.VIEW_DEMOGRAPHICS, Cap.MANAGE_CLINIC}, "retrieve": {Cap.VIEW_DEMOGRAPHICS, Cap.MANAGE_CLINIC},
                   "*": {Cap.MANAGE_CLINIC}}
