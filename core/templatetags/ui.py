from django import template

from core.formatting import format_bdt

register = template.Library()

BADGES = {
    # generic
    "active": "success", "inactive": "secondary", "expiring": "warning",
    "expired": "danger", "void": "dark",
    # orders
    "draft": "secondary", "pending": "warning", "received": "success",
    "completed": "success", "cancelled": "danger", "issued": "success",
    "refunded": "info",
    # repairs
    "diagnosing": "info", "in_progress": "primary", "waiting_parts": "warning",
    "delivered": "dark",
}


@register.filter
def bdt(value):
    return format_bdt(value)


@register.filter
def badge(value):
    """Bootstrap contextual colour for a status string."""
    return BADGES.get(str(value).lower(), "secondary")


@register.filter
def get_item(mapping, key):
    return mapping.get(key)


@register.simple_tag(takes_context=True)
def url_replace(context, **kwargs):
    """Current query string with some parameters replaced (for paging/sorting)."""
    query = context["request"].GET.copy()
    for key, value in kwargs.items():
        query[key] = value
    return query.urlencode()
