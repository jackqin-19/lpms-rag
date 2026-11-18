from ipaddress import ip_address
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.exceptions import PermissionDenied

class LocalAuthentication(SessionAuthentication):
    def authenticate(self, request):
        # The desktop workspace is local-only. Enforce CSRF even for anonymous
        # local requests, rather than inheriting DRF's anonymous exemption.
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            self.enforce_csrf(request)
        return None

class LocalWorkspacePermission(BasePermission):
    message = '当前工作区只接受本机访问；项目身份系统尚未接入。'
    def has_permission(self, request, view):
        try:
            return ip_address(request.META.get('REMOTE_ADDR', '')).is_loopback
        except ValueError:
            return False
