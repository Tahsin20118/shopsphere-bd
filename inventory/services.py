"""InventoryService: the ONLY code allowed to change stock quantities.

Design notes (see docs/architecture.md):

* Encapsulation - views, the API, PurchaseService and SalesService never touch
  ``Stock.quantity`` directly; they call the methods below.
* Atomicity - each public method runs in ``transaction.atomic()``, so a ledger
  row and its stock update commit together or not at all. When a caller wraps
  several movements in its own atomic block (e.g. completing a sale with many
  lines) one failure rolls back *all* of them.
* Concurrency - the Stock row is locked with SELECT ... FOR UPDATE before the
  balance is read, so two simultaneous sales cannot both see "5 in stock" and
  both sell 5.
"""
import uuid

from django.db import IntegrityError, transaction
from django.db.models import F

from core.exceptions import DomainError, InsufficientStockError

from .models import Stock, StockTransaction

T = StockTransaction.Type


class InventoryService:
    # ------------------------------------------------------------------ reads
    @staticmethod
    def available(product, warehouse):
        return (
            Stock.objects.filter(product=product, warehouse=warehouse)
            .values_list("quantity", flat=True)
            .first()
            or 0
        )

    # --------------------------------------------------------------- internals
    @staticmethod
    def _ensure_row(product, warehouse):
        try:
            with transaction.atomic():
                Stock.objects.get_or_create(product=product, warehouse=warehouse)
        except IntegrityError:  # another request created it first - fine
            pass

    @classmethod
    def _lock(cls, product, warehouse):
        """Return the Stock row locked for update (created on first use)."""
        cls._ensure_row(product, warehouse)
        return Stock.objects.select_for_update().get(product=product, warehouse=warehouse)

    @staticmethod
    def _write(stock, delta, transaction_type, user, reference, note, transfer_group=None):
        """Apply ``delta`` to an already-locked Stock row and log it."""
        new_quantity = stock.quantity + delta
        if new_quantity < 0:
            raise InsufficientStockError(stock.product, stock.quantity, -delta)
        # F() makes the UPDATE relative (quantity = quantity + delta) in SQL.
        Stock.objects.filter(pk=stock.pk).update(quantity=F("quantity") + delta)
        stock.quantity = new_quantity
        return StockTransaction.objects.create(
            product=stock.product,
            warehouse=stock.warehouse,
            transaction_type=transaction_type,
            quantity_change=delta,
            quantity_after=new_quantity,
            reference=reference,
            transfer_group=transfer_group,
            note=note,
            created_by=user,
        )

    # --------------------------------------------------------- public movements
    @classmethod
    @transaction.atomic
    def record_movement(cls, *, product, warehouse, quantity_change, transaction_type,
                        user=None, reference="", note=""):
        """Generic signed movement used by purchasing and sales services."""
        if quantity_change == 0:
            raise DomainError("Quantity must not be zero.")
        stock = cls._lock(product, warehouse)
        return cls._write(stock, quantity_change, transaction_type, user, reference, note)

    @classmethod
    def stock_in(cls, *, product, warehouse, quantity, user=None, reference="", note=""):
        cls._require_positive(quantity)
        return cls.record_movement(
            product=product, warehouse=warehouse, quantity_change=quantity,
            transaction_type=T.STOCK_IN, user=user, reference=reference, note=note,
        )

    @classmethod
    def stock_out(cls, *, product, warehouse, quantity, user=None, reference="", note=""):
        cls._require_positive(quantity)
        return cls.record_movement(
            product=product, warehouse=warehouse, quantity_change=-quantity,
            transaction_type=T.STOCK_OUT, user=user, reference=reference, note=note,
        )

    @classmethod
    @transaction.atomic
    def adjust_to(cls, *, product, warehouse, new_quantity, user=None, reason=""):
        """Set the counted quantity (stock-take). Negative targets are refused."""
        if new_quantity < 0:
            raise DomainError("Adjusted quantity cannot be negative.")
        if not reason.strip():
            raise DomainError("A reason is required for stock adjustments.")
        stock = cls._lock(product, warehouse)
        delta = new_quantity - stock.quantity
        if delta == 0:
            raise DomainError("The counted quantity equals the current quantity; nothing to adjust.")
        return cls._write(stock, delta, T.ADJUSTMENT, user, "", reason.strip())

    @classmethod
    @transaction.atomic
    def transfer(cls, *, product, from_warehouse, to_warehouse, quantity, user=None, note=""):
        """Move stock between warehouses as two linked ledger rows."""
        cls._require_positive(quantity)
        if from_warehouse.pk == to_warehouse.pk:
            raise DomainError("Source and destination warehouses must differ.")
        # Lock both rows in a fixed order (by warehouse id). Two opposite
        # transfers (A->B and B->A) then queue up instead of deadlocking.
        first, second = sorted([from_warehouse, to_warehouse], key=lambda w: w.pk)
        locked = {first.pk: cls._lock(product, first), second.pk: cls._lock(product, second)}
        group = uuid.uuid4()
        out_tx = cls._write(locked[from_warehouse.pk], -quantity, T.TRANSFER_OUT, user, "", note, group)
        in_tx = cls._write(locked[to_warehouse.pk], quantity, T.TRANSFER_IN, user, "", note, group)
        return out_tx, in_tx

    @staticmethod
    def _require_positive(quantity):
        if quantity is None or quantity <= 0:
            raise DomainError("Quantity must be a positive whole number.")
