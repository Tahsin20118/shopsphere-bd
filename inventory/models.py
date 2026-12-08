from django.conf import settings
from django.db import models
from django.db.models import Q

from core.models import TimeStampedModel


class Warehouse(TimeStampedModel):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    address = models.CharField(max_length=255, blank=True)
    city = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.code = (self.code or "").strip().upper()
        super().save(*args, **kwargs)


class Stock(TimeStampedModel):
    """Current quantity of one product in one warehouse.

    This row is a *cache* of the ledger: it must only be changed through
    InventoryService, which always writes a matching StockTransaction.
    """

    product = models.ForeignKey(
        "products.Product", on_delete=models.PROTECT, related_name="stock_records"
    )
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_records")
    quantity = models.IntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["product", "warehouse"], name="uniq_stock_product_warehouse"),
            # Last line of defence: the database itself refuses negative stock.
            models.CheckConstraint(condition=Q(quantity__gte=0), name="stock_quantity_gte_0"),
        ]
        indexes = [models.Index(fields=["warehouse", "product"])]
        permissions = [
            ("adjust_stock", "Can adjust stock quantities"),
            ("transfer_stock", "Can transfer stock between warehouses"),
        ]

    def __str__(self):
        return f"{self.product.sku} @ {self.warehouse.code}: {self.quantity}"


class StockTransaction(models.Model):
    """Append-only ledger of every stock change.

    ``quantity_change`` is signed (+ in, - out). ``quantity_after`` records the
    balance right after the movement, so history can be audited without replay.
    """

    class Type(models.TextChoices):
        STOCK_IN = "stock_in", "Stock in"
        STOCK_OUT = "stock_out", "Stock out"
        PURCHASE = "purchase", "Purchase received"
        SALE = "sale", "Sale"
        SALE_CANCEL = "sale_cancel", "Sale cancelled (restock)"
        ADJUSTMENT = "adjustment", "Adjustment"
        TRANSFER_IN = "transfer_in", "Transfer in"
        TRANSFER_OUT = "transfer_out", "Transfer out"

    product = models.ForeignKey("products.Product", on_delete=models.PROTECT, related_name="stock_transactions")
    warehouse = models.ForeignKey(Warehouse, on_delete=models.PROTECT, related_name="stock_transactions")
    transaction_type = models.CharField(max_length=20, choices=Type.choices)
    quantity_change = models.IntegerField()
    quantity_after = models.IntegerField()
    reference = models.CharField(max_length=40, blank=True, db_index=True)
    transfer_group = models.UUIDField(null=True, blank=True, db_index=True)
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="stock_transactions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(condition=~Q(quantity_change=0), name="stocktx_change_not_zero"),
            models.CheckConstraint(condition=Q(quantity_after__gte=0), name="stocktx_after_gte_0"),
        ]
        indexes = [
            models.Index(fields=["product", "-created_at"]),
            models.Index(fields=["warehouse", "-created_at"]),
            models.Index(fields=["transaction_type"]),
        ]

    def __str__(self):
        return f"{self.get_transaction_type_display()} {self.quantity_change:+d} {self.product.sku}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError("Stock transactions are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Stock transactions cannot be deleted.")
