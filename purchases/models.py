from django.conf import settings
from django.db import models
from django.db.models import F, Q, Sum

from core.models import NumberedDocument, TimeStampedModel


class PurchaseOrder(NumberedDocument):
    NUMBER_PREFIX = "PO"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    supplier = models.ForeignKey("suppliers.Supplier", on_delete=models.PROTECT, related_name="purchase_orders")
    warehouse = models.ForeignKey(
        "inventory.Warehouse", on_delete=models.PROTECT, related_name="purchase_orders",
        help_text="Warehouse that receives the goods.",
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    order_date = models.DateField()
    expected_date = models.DateField(null=True, blank=True)
    shipping_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    received_at = models.DateTimeField(null=True, blank=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="received_purchase_orders",
    )

    class Meta:
        ordering = ["-order_date", "-id"]
        constraints = [
            models.CheckConstraint(condition=Q(subtotal__gte=0), name="po_subtotal_gte_0"),
            models.CheckConstraint(condition=Q(shipping_cost__gte=0), name="po_shipping_gte_0"),
        ]
        indexes = [
            models.Index(fields=["status", "-order_date"]),
            models.Index(fields=["supplier", "-order_date"]),
        ]
        permissions = [("receive_purchaseorder", "Can receive purchase orders into stock")]

    @property
    def is_editable(self):
        return self.status in (self.Status.DRAFT, self.Status.PENDING)

    def recalculate_totals(self):
        """Compute subtotal in SQL: SUM(quantity * unit_cost) over the items."""
        agg = self.items.aggregate(total=Sum(F("quantity") * F("unit_cost")))
        self.subtotal = agg["total"] or 0
        self.total = self.subtotal + self.shipping_cost


class PurchaseItem(TimeStampedModel):
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="purchase_items")
    quantity = models.PositiveIntegerField()
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["order", "product"], name="uniq_purchase_item_product"),
            models.CheckConstraint(condition=Q(quantity__gt=0), name="purchase_item_qty_gt_0"),
            models.CheckConstraint(condition=Q(unit_cost__gte=0), name="purchase_item_cost_gte_0"),
        ]

    @property
    def line_total(self):
        return self.quantity * self.unit_cost
