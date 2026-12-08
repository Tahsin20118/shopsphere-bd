"""SalesService and PaymentService.

Composition: SalesService coordinates InventoryService (stock), PaymentService
(money) and the Invoice/Payment models inside ONE database transaction, so a
sale either fully happens (stock deducted + payment + invoice + status) or not
at all.
"""
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils import timezone

from core.exceptions import DomainError, InvalidStateError
from inventory.models import StockTransaction
from inventory.services import InventoryService

from .models import Invoice, Payment, SalesItem, SalesOrder
from .payments import get_processor

Status = SalesOrder.Status


class PaymentService:
    @staticmethod
    def record_payment(order, *, method, reference="", provider="", user=None):
        """Validate with the method's strategy and store a completed Payment
        for the full order total."""
        processor = get_processor(method)
        reference, provider = processor.normalise(reference, provider)
        processor.validate(amount=order.total_amount, reference=reference, provider=provider)
        return Payment.objects.create(
            order=order, method=method, amount=order.total_amount,
            reference=reference, provider=provider,
            paid_at=timezone.now(), received_by=user,
        )

    @staticmethod
    def refund(order):
        return order.payments.filter(status=Payment.Status.COMPLETED).update(
            status=Payment.Status.REFUNDED, updated_at=timezone.now()
        )


class SalesService:
    # ------------------------------------------------------------ validation
    @staticmethod
    def _validate(lines, discount):
        if not lines:
            raise DomainError("A sales order needs at least one product line.")
        seen, subtotal = set(), 0
        for line in lines:
            if line.quantity is None or line.quantity <= 0:
                raise DomainError("Quantities must be positive.")
            if line.unit_price < 0:
                raise DomainError("Unit price cannot be negative.")
            if not line.product.is_active:
                raise DomainError(f"{line.product.name} is inactive and cannot be sold.")
            if line.product.pk in seen:
                raise DomainError(f"{line.product.name} is listed more than once.")
            seen.add(line.product.pk)
            subtotal += line.quantity * line.unit_price
        if discount < 0:
            raise DomainError("Discount cannot be negative.")
        if discount > subtotal:
            raise DomainError("Discount cannot exceed the order subtotal.")

    @staticmethod
    def _replace_items(order, lines, discount):
        order.items.all().delete()
        SalesItem.objects.bulk_create(
            SalesItem(order=order, product=line.product, quantity=line.quantity,
                      unit_price=line.unit_price, unit_cost=line.product.purchase_price)
            for line in lines
        )
        order.discount_amount = discount
        order.recalculate_totals()
        order.save()  # row is locked / newly created, so a full save is safe

    # --------------------------------------------------------------- commands
    @classmethod
    @transaction.atomic
    def create_order(cls, *, warehouse, lines, user=None, customer=None, discount=0,
                     payment_method=SalesOrder.PaymentMethod.CASH, notes=""):
        cls._validate(lines, discount)
        order = SalesOrder.objects.create(
            customer=customer, warehouse=warehouse,
            payment_method=payment_method, notes=notes, created_by=user,
        )  # discount is applied in _replace_items once the subtotal is known
        cls._replace_items(order, lines, discount)
        return order

    @classmethod
    @transaction.atomic
    def update_order(cls, order, *, warehouse, lines, customer=None, discount=0,
                     payment_method=SalesOrder.PaymentMethod.CASH, notes=""):
        order = SalesOrder.objects.select_for_update().get(pk=order.pk)
        if order.status != Status.PENDING:
            raise InvalidStateError(f"{order.number} is {order.get_status_display().lower()} and cannot be edited.")
        cls._validate(lines, discount)
        order.customer, order.warehouse = customer, warehouse
        order.payment_method, order.notes = payment_method, notes
        cls._replace_items(order, lines, discount)
        return order

    @classmethod
    @transaction.atomic
    def complete_order(cls, order, *, user=None, payment_method=None, reference="", provider=""):
        """Complete a pending sale: check + deduct stock, take payment, issue invoice.

        Everything below is one atomic transaction. If any line has too little
        stock (InsufficientStockError) or the payment details are invalid
        (PaymentError), the exception propagates, the transaction rolls back and
        NO stock is deducted for ANY line.

        The order row is locked and its status re-checked, so a double click
        cannot deduct stock twice.
        """
        order = SalesOrder.objects.select_for_update().get(pk=order.pk)
        if order.status != Status.PENDING:
            raise InvalidStateError(
                f"{order.number} is {order.get_status_display().lower()}; only pending orders can be completed."
            )
        items = list(order.items.select_related("product").order_by("product_id"))
        for item in items:  # fixed lock order (by product id) prevents deadlocks
            InventoryService.record_movement(
                product=item.product, warehouse=order.warehouse,
                quantity_change=-item.quantity,
                transaction_type=StockTransaction.Type.SALE,
                user=user, reference=order.number,
            )
            item.unit_cost = item.product.purchase_price  # cost snapshot for profit reports
        SalesItem.objects.bulk_update(items, ["unit_cost"])

        method = payment_method or order.payment_method
        PaymentService.record_payment(order, method=method, reference=reference, provider=provider, user=user)

        now = timezone.now()
        Invoice.objects.create(order=order, invoice_number=f"INV-{now.year}-{order.pk:06d}", issued_at=now)
        order.payment_method = method
        order.status = Status.COMPLETED
        order.completed_at = now
        order.save(update_fields=["payment_method", "status", "completed_at", "updated_at"])
        return order

    @classmethod
    @transaction.atomic
    def cancel_order(cls, order, *, user=None):
        """Cancel a sale. Pending: just mark cancelled (no stock was taken).
        Completed: restore stock once, refund the payment, void the invoice."""
        order = SalesOrder.objects.select_for_update().get(pk=order.pk)
        if order.status == Status.CANCELLED:
            raise InvalidStateError(f"{order.number} is already cancelled.")
        if order.status == Status.COMPLETED:
            if user is not None and not user.has_perm("sales.cancel_salesorder"):
                raise PermissionDenied("You may not cancel completed sales.")
            for item in order.items.select_related("product").order_by("product_id"):
                InventoryService.record_movement(
                    product=item.product, warehouse=order.warehouse,
                    quantity_change=item.quantity,
                    transaction_type=StockTransaction.Type.SALE_CANCEL,
                    user=user, reference=order.number, note="Sale cancelled",
                )
            PaymentService.refund(order)
            Invoice.objects.filter(order=order).update(status=Invoice.Status.VOID)
        order.status = Status.CANCELLED
        order.cancelled_at = timezone.now()
        order.save(update_fields=["status", "cancelled_at", "updated_at"])
        return order
