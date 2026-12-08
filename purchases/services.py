"""PurchaseService: purchasing workflow (draft -> pending -> received)."""
from django.db import transaction
from django.utils import timezone

from core.exceptions import DomainError, InvalidStateError
from inventory.models import StockTransaction
from inventory.services import InventoryService

from .models import PurchaseItem, PurchaseOrder

Status = PurchaseOrder.Status


class PurchaseService:
    # ------------------------------------------------------------ validation
    @staticmethod
    def _validate_lines(lines):
        if not lines:
            raise DomainError("A purchase order needs at least one product line.")
        seen = set()
        for line in lines:
            if line.quantity is None or line.quantity <= 0:
                raise DomainError("Quantities must be positive.")
            if line.unit_price < 0:
                raise DomainError("Unit cost cannot be negative.")
            if line.product.pk in seen:
                raise DomainError(f"{line.product.name} is listed more than once.")
            seen.add(line.product.pk)

    @staticmethod
    def _replace_items(order, lines):
        order.items.all().delete()
        PurchaseItem.objects.bulk_create(
            PurchaseItem(order=order, product=line.product, quantity=line.quantity, unit_cost=line.unit_price)
            for line in lines
        )
        order.recalculate_totals()
        order.save()  # row is locked / newly created, so a full save is safe

    # --------------------------------------------------------------- commands
    @classmethod
    @transaction.atomic
    def create_order(cls, *, supplier, warehouse, lines, order_date, user=None,
                     expected_date=None, shipping_cost=0, notes="", submit=False):
        cls._validate_lines(lines)
        order = PurchaseOrder.objects.create(
            supplier=supplier, warehouse=warehouse, order_date=order_date,
            expected_date=expected_date, shipping_cost=shipping_cost, notes=notes,
            created_by=user,
            status=Status.PENDING if submit else Status.DRAFT,
        )
        cls._replace_items(order, lines)
        return order

    @classmethod
    @transaction.atomic
    def update_order(cls, order, *, supplier, warehouse, lines, order_date,
                     expected_date=None, shipping_cost=0, notes=""):
        order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if not order.is_editable:
            raise InvalidStateError(f"{order.number} is {order.get_status_display().lower()} and can no longer be edited.")
        cls._validate_lines(lines)
        order.supplier, order.warehouse = supplier, warehouse
        order.order_date, order.expected_date = order_date, expected_date
        order.shipping_cost, order.notes = shipping_cost, notes
        cls._replace_items(order, lines)
        return order

    @classmethod
    @transaction.atomic
    def submit(cls, order):
        order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if order.status != Status.DRAFT:
            raise InvalidStateError("Only draft orders can be submitted.")
        order.status = Status.PENDING
        order.save(update_fields=["status", "updated_at"])
        return order

    @classmethod
    @transaction.atomic
    def receive(cls, order, user=None):
        """Book the goods into stock. Runs at most once per order.

        The order row is locked first (SELECT ... FOR UPDATE) and its status is
        re-read under the lock. If two requests (double click, two tabs, API +
        UI) race, the second waits, then sees RECEIVED and is rejected, so stock
        can never be added twice.
        """
        order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if order.status != Status.PENDING:
            raise InvalidStateError(
                f"{order.number} is {order.get_status_display().lower()}; only pending orders can be received."
            )
        items = order.items.select_related("product").order_by("product_id")
        for item in items:  # consistent lock order across orders
            InventoryService.record_movement(
                product=item.product, warehouse=order.warehouse,
                quantity_change=item.quantity,
                transaction_type=StockTransaction.Type.PURCHASE,
                user=user, reference=order.number,
                note=f"Received from {order.supplier.company_name}",
            )
            # Keep the catalogue cost at the latest supplier price.
            item.product.purchase_price = item.unit_cost
            item.product.save(update_fields=["purchase_price", "updated_at"])
        order.status = Status.RECEIVED
        order.received_at = timezone.now()
        order.received_by = user
        order.save(update_fields=["status", "received_at", "received_by", "updated_at"])
        return order

    @classmethod
    @transaction.atomic
    def cancel(cls, order):
        order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)
        if not order.is_editable:
            raise InvalidStateError(
                f"{order.number} is {order.get_status_display().lower()} and cannot be cancelled."
            )
        order.status = Status.CANCELLED
        order.save(update_fields=["status", "updated_at"])
        return order
