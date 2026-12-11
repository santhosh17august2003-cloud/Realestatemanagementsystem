from rest_framework.permissions import BasePermission


def has_role(user, role):
    if not user or not user.is_authenticated:
        return False
    if user.is_staff or user.is_superuser:
        return role == 'admin'
    return getattr(getattr(user, 'profile', None), 'role', None) == role


class IsBuyer(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, 'buyer')


class IsSeller(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, 'seller')


class IsAdmin(BasePermission):
    def has_permission(self, request, view):
        return has_role(request.user, 'admin')
