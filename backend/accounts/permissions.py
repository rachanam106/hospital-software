from rest_framework.permissions import BasePermission

from .tenancy import request_caps, request_membership


class PasswordChangeNotRequired(BasePermission):
    """Blocks every API call while the user still has to change their password
    (FR-AUTH-06), except views that set `allow_during_password_change = True`."""

    message = "Password change required before continuing."

    def has_permission(self, request, view):
        if getattr(view, "allow_during_password_change", False):
            return True
        user = request.user
        return not (user and user.is_authenticated and user.must_change_password)


class HasClinicMembership(BasePermission):
    message = "No active clinic membership."

    def has_permission(self, request, view):
        return request_membership(request, required=False) is not None


def HasCap(*caps: str):
    """Permission class requiring ANY of the given capabilities."""

    class _HasCap(BasePermission):
        message = "You do not have permission to perform this action."

        def has_permission(self, request, view):
            have = request_caps(request)
            return any(c in have for c in caps)

    _HasCap.__name__ = f"HasCap({','.join(caps)})"
    return _HasCap
