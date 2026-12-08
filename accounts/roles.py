"""Role -> permission matrix.

Each role is a Django Group. Permissions are standard model permissions
(add/change/delete/view) plus a few custom ones declared in model Meta
(adjust_stock, receive_purchaseorder, complete_salesorder, ...).
Views and API endpoints check these permissions on the server, so hiding a
button in a template is never the only protection.
"""
from django.contrib.auth.models import Group, Permission
from django.db.models import Q

from .models import User

PROJECT_APPS = [
    "accounts", "products", "inventory", "suppliers", "customers",
    "purchases", "sales", "warranty", "repairs", "reports", "core",
]

ALL_ACTIONS = ("add", "change", "delete", "view")


def perms(app, model, actions=ALL_ACTIONS):
    return [f"{app}.{action}_{model}" for action in actions]


def _sales_staff():
    return (
        perms("products", "product", ["view"])
        + perms("products", "category", ["view"])
        + perms("customers", "customer", ["add", "change", "view"])
        + perms("sales", "salesorder", ["add", "change", "view"])
        + ["sales.complete_salesorder"]
        + perms("sales", "invoice", ["view"])
        + perms("sales", "payment", ["view"])
        + perms("inventory", "stock", ["view"])
        + perms("inventory", "warehouse", ["view"])
        + perms("warranty", "warranty", ["add", "change", "view"])
        + perms("repairs", "servicerequest", ["add", "change", "view"])
        + ["reports.view_dashboard"]
    )


def _inventory_staff():
    return (
        perms("products", "product", ["add", "change", "view"])
        + perms("products", "category", ["add", "change", "view"])
        + perms("inventory", "warehouse", ["view"])
        + perms("inventory", "stock", ["view"])
        + ["inventory.adjust_stock", "inventory.transfer_stock"]
        + perms("inventory", "stocktransaction", ["add", "view"])
        + perms("suppliers", "supplier", ["view"])
        + perms("purchases", "purchaseorder", ["add", "change", "view"])
        + ["purchases.receive_purchaseorder"]
        + perms("warranty", "warranty", ["view"])
        + ["reports.view_dashboard", "reports.view_inventory_reports"]
    )


MANAGER_EXCLUDED = {
    "accounts.add_user", "accounts.change_user", "accounts.delete_user",
    "core.change_shopsettings",
}


def _resolve(codenames):
    query = Q()
    for full in codenames:
        app, codename = full.split(".")
        query |= Q(content_type__app_label=app, codename=codename)
    return Permission.objects.filter(query) if codenames else Permission.objects.none()


def project_permissions():
    return Permission.objects.filter(content_type__app_label__in=PROJECT_APPS)


def permissions_for_role(role):
    if role == User.Role.ADMIN:
        return project_permissions()
    if role == User.Role.MANAGER:
        excluded = Q()
        for full in MANAGER_EXCLUDED:
            app, codename = full.split(".")
            excluded |= Q(content_type__app_label=app, codename=codename)
        return project_permissions().exclude(excluded)
    if role == User.Role.SALES:
        return _resolve(_sales_staff())
    if role == User.Role.INVENTORY:
        return _resolve(_inventory_staff())
    return Permission.objects.none()


def setup_roles():
    """Create/refresh the four role groups. Safe to call repeatedly."""
    for role in User.Role:
        group, _ = Group.objects.get_or_create(name=role.label)
        group.permissions.set(permissions_for_role(role.value))
    # Put existing users into their group (e.g. after a fresh migrate).
    for user in User.objects.all():
        user.sync_group()
