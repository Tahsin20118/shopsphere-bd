from datetime import timedelta

from django.utils import timezone

from .models import EXPIRING_SOON_DAYS, Warranty


class WarrantyService:
    @staticmethod
    def register(*, product, serial_number, purchase_date, duration_months=12,
                 customer=None, sales_order=None, notes=""):
        return Warranty.objects.create(
            product=product, customer=customer, sales_order=sales_order,
            serial_number=serial_number, purchase_date=purchase_date,
            duration_months=duration_months, notes=notes,
        )

    @staticmethod
    def lookup(serial_number):
        return Warranty.objects.select_related("product", "customer").filter(
            serial_number__iexact=serial_number.strip()
        )

    @staticmethod
    def expiring_soon(days=EXPIRING_SOON_DAYS, today=None):
        today = today or timezone.localdate()
        return (
            Warranty.objects.select_related("product", "customer")
            .filter(is_void=False, expires_on__gte=today, expires_on__lte=today + timedelta(days=days))
            .order_by("expires_on")
        )

    @staticmethod
    def filter_by_status(queryset, status, today=None):
        """Translate a status name into a database filter (no Python loops)."""
        today = today or timezone.localdate()
        soon = today + timedelta(days=EXPIRING_SOON_DAYS)
        S = Warranty.Status
        if status == S.VOID:
            return queryset.filter(is_void=True)
        queryset = queryset.filter(is_void=False)
        if status == S.EXPIRED:
            return queryset.filter(expires_on__lt=today)
        if status == S.EXPIRING:
            return queryset.filter(expires_on__gte=today, expires_on__lte=soon)
        if status == S.ACTIVE:
            return queryset.filter(expires_on__gt=soon)
        return queryset
