import calendar
from datetime import date, timedelta

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from core.models import TimeStampedModel

EXPIRING_SOON_DAYS = 30


def add_months(start, months):
    """Add calendar months, clamping the day (31 Jan + 1 month = 28/29 Feb)."""
    month_index = start.month - 1 + months
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


class Warranty(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        EXPIRING = "expiring", "Expiring soon"
        EXPIRED = "expired", "Expired"
        VOID = "void", "Void"

    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="warranties")
    customer = models.ForeignKey(
        "customers.Customer", null=True, blank=True, on_delete=models.PROTECT, related_name="warranties"
    )
    sales_order = models.ForeignKey(
        "sales.SalesOrder", null=True, blank=True, on_delete=models.SET_NULL, related_name="warranties"
    )
    serial_number = models.CharField(max_length=80)
    purchase_date = models.DateField()
    duration_months = models.PositiveIntegerField(default=12, validators=[MinValueValidator(1)])
    expires_on = models.DateField(editable=False)
    is_void = models.BooleanField(default=False, help_text="Voided warranties are never active.")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["expires_on"]
        verbose_name_plural = "warranties"
        constraints = [
            models.UniqueConstraint(fields=["product", "serial_number"], name="uniq_warranty_product_serial"),
            models.CheckConstraint(condition=Q(duration_months__gt=0), name="warranty_duration_gt_0"),
        ]
        indexes = [models.Index(fields=["expires_on"]), models.Index(fields=["serial_number"])]

    def save(self, *args, **kwargs):
        self.serial_number = self.serial_number.strip().upper()
        self.expires_on = add_months(self.purchase_date, self.duration_months)
        super().save(*args, **kwargs)

    def status_on(self, today=None):
        today = today or timezone.localdate()
        if self.is_void:
            return self.Status.VOID
        if self.expires_on < today:
            return self.Status.EXPIRED
        if self.expires_on <= today + timedelta(days=EXPIRING_SOON_DAYS):
            return self.Status.EXPIRING
        return self.Status.ACTIVE

    @property
    def status(self):
        return self.status_on()

    @property
    def status_label(self):
        return self.Status(self.status).label

    @property
    def days_remaining(self):
        return (self.expires_on - timezone.localdate()).days

    def __str__(self):
        return f"{self.product.sku} / {self.serial_number}"
