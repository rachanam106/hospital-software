from rest_framework import serializers, viewsets

from accounts.permissions import HasCap, HasClinicMembership
from accounts.roles import Cap
from accounts.tenancy import request_membership

from .models import AuditEvent


class AuditEventSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", default=None, read_only=True)

    class Meta:
        model = AuditEvent
        fields = ["id", "action", "object_type", "object_id", "details", "username", "ip_address", "created_at"]


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    """FR-AUD-05: only VIEW_AUDIT, only this clinic, read-only."""

    serializer_class = AuditEventSerializer
    permission_classes = [HasClinicMembership, HasCap(Cap.VIEW_AUDIT)]

    def get_queryset(self):
        qs = AuditEvent.objects.filter(clinic=request_membership(self.request).clinic).select_related("user")
        p = self.request.query_params
        if p.get("action"):
            qs = qs.filter(action__startswith=p["action"])
        if p.get("user"):
            qs = qs.filter(user__username=p["user"])
        return qs
