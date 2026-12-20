"""
Base viewset for clinic-owned resources.

- queryset is always filtered to the requester's active clinic (FR-TEN-03)
- `clinic` is set server-side on create, never taken from the client
- per-action capability requirements via `action_caps`
- create/update/delete are written to the audit log
"""
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from audit.utils import audit

from .permissions import HasClinicMembership
from .tenancy import request_caps, request_membership


class TenantModelViewSet(viewsets.ModelViewSet):
    # {"list": {...caps}, "create": {...}, "*": default}. User needs ANY listed cap.
    action_caps: dict[str, set[str]] = {}
    audit_object_type: str = ""

    def get_permissions(self):
        return [*super().get_permissions(), HasClinicMembership()]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        required = self.action_caps.get(self.action, self.action_caps.get("*"))
        if required and not (required & request_caps(request)):
            raise PermissionDenied("You do not have permission to perform this action.")

    @property
    def clinic(self):
        return request_membership(self.request).clinic

    @property
    def membership(self):
        return request_membership(self.request)

    def get_queryset(self):
        return super().get_queryset().filter(clinic=self.clinic)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.request and self.request.user.is_authenticated:
            m = request_membership(self.request, required=False)
            ctx["clinic"] = m.clinic if m else None
            ctx["caps"] = request_caps(self.request)
        return ctx

    def _audit_type(self):
        return self.audit_object_type or self.get_queryset().model.__name__

    def perform_create(self, serializer):
        obj = serializer.save(clinic=self.clinic)
        audit(self.request, f"{self._audit_type()}.create", obj)

    def perform_update(self, serializer):
        obj = serializer.save()
        audit(self.request, f"{self._audit_type()}.update", obj,
              {"fields": sorted(serializer.validated_data.keys())})

    def perform_destroy(self, instance):
        audit(self.request, f"{self._audit_type()}.delete", instance)
        instance.delete()
