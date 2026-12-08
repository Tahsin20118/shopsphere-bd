from django.conf import settings
from django.db import models
from django.db.models import F, Q, Sum

from core.models import NumberedDocument, TimeStampedModel


class SalesOrder(NumberedDocument):
    NUMBER_PREFIX = "SO"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentMethod(models.TextChoices):
        CASH = "cash", "Cash"
        CARD = "card", "Card"
        BANK_TRANSFER = "bank_transfer", "Bank transfer"
        MFS = "mfs", "Mobile financial service (bKash, Nagad, ...)"

    customer = models.ForeignKey(
        "customers.Customer", null=True, blank=True, on_delete=models.PROTECT,
        related_name="sales_orders", help_text="Leave empty for a walk-in (guest) customer.",
    )
    warehouse = models.ForeignKey(
        "inventory.Warehouse", on_delete=models.PROTECT, related_name="sales_orders",
        help_text="Warehouse the goods are sold from.",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.CASH)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(discount_amount__gte=0), name="so_discount_gte_0"),
            models.CheckConstraint(condition=Q(total_amount__gte=0), name="so_total_gte_0"),
            models.CheckConstraint(condition=Q(discount_amount__lte=F("subtotal")), name="so_discount_lte_subtotal"),
        ]
        indexes = [
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["completed_at"]),
            models.Index(fields=["customer", "-created_at"]),
        ]
        permissions = [
            ("complete_salesorder", "Can complete sales orders (deduct stock, take payment)"),
            ("cancel_salesorder", "Can cancel completed sales orders (restores stock)"),
        ]

    @property
    def is_editable(self):
        return self.status == self.Status.PENDING

    @property
    def customer_name(self):
        return self.customer.name if self.customer_id else "Walk-in customer"

    def recalculate_totals(self):
        agg = self.items.aggregate(total=Sum(F("quantity") * F("unit_price")))
        self.subtotal = agg["total"] or 0
        self.total_amount = self.subtotal - self.discount_amount


class SalesItem(TimeStampedModel):
    order = models.ForeignKey(SalesOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="sales_items")
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    # Cost snapshot taken when the sale completes; makes profit reports
    # independent of later purchase-price changes.
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="uniq_sales_item_product"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="sales_item_qty_gt_0"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="sales_item_price_gte_0"),
        ]

    @property
    def line_total(self):
        return self.quantity * self.unit_price


class Payment(TimeStampedModel):
    class Status(models.TextChoices):
        COMPLETED = "completed", "Completed"
        REFUNDED = "refunded", "Refunded"

    order = models.ForeignKey(SalesOrder, on_delete=models.PROTECT, related_name="payments")
    method = models.CharField(max_length=20, choices=SalesOrder.PaymentMethod.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.COMPLETED)
    reference = models.CharField("Transaction / approval reference", max_length=60, blank=True)
    provider = models.CharField(max_length=30, blank=True, help_text="e.g. bKash, Nagad, Rocket")
    paid_at = models.DateTimeField()
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="payments_received"
    )

    class Meta:
        ordering = ["-paid_at"]
        constraints = [
            models.CheckConstraint(condition=Q(amount__gte=0), name="payment_amount_gte_0"),
            # At most one *active* payment per order.
            models.UniqueConstraint(
                fields=["order"], condition=Q(status="completed"), name="uniq_active_payment_per_order"
            ),
        ]
        indexes = [models.Index(fields=["method", "paid_at"])]


class Invoice(TimeStampedModel):
    class Status(models.TextChoices):
        ISSUED = "issued", "Issued"
        VOID = "void", "Void"

    order = models.OneToOneField(SalesOrder, on_delete=models.PROTECT, related_name="invoice")
    invoice_number = models.CharField(max_length=24, unique=True)
    issued_at = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ISSUED)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return self.invoice_number
