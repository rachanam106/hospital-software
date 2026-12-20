from .models import AuditEvent


def _client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def audit(request, action: str, obj=None, details: dict | None = None, clinic=None, user=None):
    from accounts.tenancy import request_membership

    if clinic is None:
        clinic = getattr(obj, "clinic", None)
    if clinic is None and request is not None:
        m = request_membership(request, required=False)
        clinic = m.clinic if m else None
    if user is None and request is not None and request.user.is_authenticated:
        user = request.user
    return AuditEvent.objects.create(
        clinic=clinic,
        user=user,
        action=action,
        object_type=obj.__class__.__name__ if obj is not None else "",
        object_id=str(getattr(obj, "pk", "") or ""),
        details=details or {},
        ip_address=_client_ip(request) if request is not None else None,
    )
