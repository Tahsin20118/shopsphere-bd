from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base: created_at / updated_at on every business table."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class NumberedDocument(TimeStampedModel):
    """Abstract base for business documents (purchase orders, sales orders,
    service requests).

    The human-readable number (e.g. ``PO-000042``) is derived from the primary
    key. That makes it unique and race-free without a separate counter table.
    """

    NUMBER_PREFIX = "DOC"

    number = models.CharField(
        max_length=20, unique=True, null=True, blank=True, editable=False
    )
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="%(app_label)s_%(class)s_created",
    )

    class Meta:
        abstract = True

    def __str__(self):
        return self.number or f"{self.NUMBER_PREFIX} (unsaved)"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.number:
            self.number = f"{self.NUMBER_PREFIX}-{self.pk:06d}"
            type(self).objects.filter(pk=self.pk).update(number=self.number)


class ShopSettings(models.Model):
    """Singleton row (pk=1) holding shop details printed on invoices."""

    shop_name = models.CharField(max_length=120, default="ShopSphere BD")
    address = models.CharField(max_length=255, blank=True, default="Dhaka, Bangladesh")
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    invoice_footer = models.CharField(
        max_length=255, blank=True, default="Thank you for shopping with us!"
    )

    class Meta:
        verbose_name = "shop settings"
        verbose_name_plural = "shop settings"

    def __str__(self):
        return self.shop_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


def validate_image_size(image):
    limit = getattr(settings, "MAX_IMAGE_UPLOAD_BYTES", 2 * 1024 * 1024)
    if image.size > limit:
        raise ValidationError(f"Image too large (max {limit // (1024 * 1024)} MB).")


IMAGE_VALIDATORS = [
    FileExtensionValidator(["jpg", "jpeg", "png", "webp"]),
    validate_image_size,
]
