from rest_framework.permissions import BasePermission, DjangoModelPermissions


class ModelPermissionsWithView(DjangoModelPermissions):
    """DRF's DjangoModelPermissions does not protect GET by default.
    This subclass also requires the model's ``view`` permission for reads,
    so API access follows exactly the same role matrix as the web UI."""

    perms_map = {
        **DjangoModelPermissions.perms_map,
        "GET": ["%(app_label)s.view_%(model_name)s"],
        "OPTIONS": ["%(app_label)s.view_%(model_name)s"],
        "HEAD": ["%(app_label)s.view_%(model_name)s"],
    }


def require_perm(codename):
    """Build a permission class that demands one specific permission,
    e.g. require_perm("purchases.receive_purchaseorder")."""

    class _Permission(BasePermission):
        message = f"You need the '{codename}' permission."

        def has_permission(self, request, view):
            return bool(request.user and request.user.is_authenticated and request.user.has_perm(codename))

    _Permission.__name__ = f"Require_{codename.replace('.', '_')}"
    return _Permission
