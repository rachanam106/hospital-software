from rest_framework.authentication import SessionAuthentication


class CsrfEnforcedSessionAuthentication(SessionAuthentication):
    """DRF session auth. DRF already enforces CSRF for authenticated unsafe
    requests; this subclass exists so the policy is explicit and in one place."""
