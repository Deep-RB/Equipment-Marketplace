"""Security headers Django does not set by itself."""
from django.conf import settings


def policy_header(policy):
    return "; ".join(f"{name} {' '.join(sources)}" for name, sources in policy.items())


class SecurityHeadersMiddleware:
    """Content-Security-Policy (settings.CONTENT_SECURITY_POLICY) and Permissions-Policy on every
    response. A view that needs a stricter policy (dispute evidence, for one) sets its own and keeps it."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.csp = policy_header(settings.CONTENT_SECURITY_POLICY)
        self.csp_header = ("Content-Security-Policy-Report-Only" if settings.CSP_REPORT_ONLY
                           else "Content-Security-Policy")

    def __call__(self, request):
        response = self.get_response(request)
        if "Content-Security-Policy" not in response:
            response.headers.setdefault(self.csp_header, self.csp)
        response.headers.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        return response
