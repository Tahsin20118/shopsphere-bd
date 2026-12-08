from django.db import models

from core.models import TimeStampedModel


class Supplier(TimeStampedModel):
    company_name = models.CharField(max_length=150, unique=True)
    contact_person = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=80, blank=True)
    business_id = models.CharField(
        "BIN / TIN / trade licence", max_length=50, blank=True,
        help_text="Optional business identification number.",
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["company_name"]

    def __str__(self):
        return self.company_name
