from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q

from core.models import NumberedDocument


class ServiceRequest(NumberedDocument):
    NUMBER_PREFIX = "SR"

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        DIAGNOSING = "diagnosing", "Diagnosing"
        IN_PROGRESS = "in_progress", "In progress"
        WAITING_PARTS = "waiting_parts", "Waiting for parts"
        COMPLETED = "completed", "Completed"
        DELIVERED = "delivered", "Delivered"

    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="service_requests")
    product = models.ForeignKey(
        "products.Product", null=True, blank=True, on_delete=models.PROTECT, related_name="service_requests"
    )
    device_name = models.CharField(
        max_length=150, blank=True, help_text="Use when the device is not in the product catalogue."
    )
    serial_number = models.CharField(max_length=80, blank=True, db_index=True)
    problem_description = models.TextField()
    technician = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_repairs",
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.RECEIVED)
    estimated_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    final_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    completed_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(estimated_cost__gte=0), name="repair_estimate_gte_0"),
            models.CheckConstraint(
                condition=Q(final_cost__isnull=True) | Q(final_cost__gte=0), name="repair_final_gte_0"
            ),
        ]
        indexes = [models.Index(fields=["status", "-created_at"])]

    def clean(self):
        if not self.product_id and not self.device_name.strip():
            raise ValidationError("Select a catalogue product or type the device name.")

    @property
    def device_label(self):
        return str(self.product) if self.product_id else self.device_name

    @property
    def is_open(self):
        return self.status not in (self.Status.COMPLETED, self.Status.DELIVERED)


class ServiceLog(models.Model):
    """Status history of a service request (the "service history")."""

    request = models.ForeignKey(ServiceRequest, on_delete=models.CASCADE, related_name="logs")
    from_status = models.CharField(max_length=15, blank=True)
    to_status = models.CharField(max_length=15, choices=ServiceRequest.Status.choices)
    note = models.CharField(max_length=255, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
