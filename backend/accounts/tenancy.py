"""
Tenant resolution.

The active clinic for a request is the user's active Membership, chosen by
session["clinic_id"] (set at login or via /auth/switch-clinic/), falling back
to the user's first active membership. Every clinic-owned query must go
through `request_membership(request).clinic`.
"""
from django.core.exceptions import PermissionDenied

from .models import Membership
from .roles import caps_for_roles

SESSION_CLINIC_KEY = "clinic_id"
_CACHE_ATTR = "_cached_membership"


def request_membership(request, required: bool = True) -> Membership | None:
    req = getattr(request, "_request", request)  # DRF Request wraps HttpRequest
    if hasattr(req, _CACHE_ATTR):
        m = getattr(req, _CACHE_ATTR)
    else:
        m = None
        user = req.user
        if user and user.is_authenticated:
            qs = Membership.objects.select_related("clinic").filter(
                user=user, is_active=True, clinic__is_active=True
            )
            clinic_id = req.session.get(SESSION_CLINIC_KEY)
            if clinic_id:
                m = qs.filter(clinic_id=clinic_id).first()
            if m is None:
                m = qs.order_by("id").first()
        setattr(req, _CACHE_ATTR, m)
    if m is None and required:
        raise PermissionDenied("No active clinic membership.")
    return m


def request_caps(request) -> set[str]:
    m = request_membership(request, required=False)
    return caps_for_roles(m.roles) if m else set()


def has_cap(request, cap: str) -> bool:
    return cap in request_caps(request)
