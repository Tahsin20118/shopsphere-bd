from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied

from core.dto import OrderLine
from core.exceptions import DomainError, InsufficientStockError, InvalidStateError, PaymentError
from inventory.models import StockTransaction
from inventory.services import InventoryService
from sales.models import Invoice, Payment, SalesOrder
from sales.payments import get_processor
from sales.services import SalesService

pytestmark = pytest.mark.django_db


def qty(p, w):
    return InventoryService.available(p, w)


def new_order(warehouse, lines, **kw):
    return SalesService.create_order(warehouse=warehouse, lines=lines, **kw)


def test_sale_completion_20_to_25_wait_20_minus_5(stocked, warehouse, customer):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("72000"))], customer=customer)
    assert qty(stocked, warehouse) == 20  # pending orders do not touch stock
    SalesService.complete_order(order)
    assert qty(stocked, warehouse) == 15
    order.refresh_from_db()
    assert order.status == SalesOrder.Status.COMPLETED and order.completed_at
    tx = StockTransaction.objects.get(reference=order.number, transaction_type="sale")
    assert (tx.quantity_change, tx.quantity_after) == (-5, 15)


def test_spec_example_purchase_then_sale(stocked, warehouse, supplier):
    """20 units + purchase 10 = 30; sale of 5 = 25."""
    from datetime import date

    from purchases.services import PurchaseService
    po = PurchaseService.create_order(supplier=supplier, warehouse=warehouse, order_date=date(2026, 6, 1),
                                      lines=[OrderLine(stocked, 10, Decimal("60000"))], submit=True)
    PurchaseService.receive(po)
    assert qty(stocked, warehouse) == 30
    so = new_order(warehouse, [OrderLine(stocked, 5, Decimal("72000"))])
    SalesService.complete_order(so)
    assert qty(stocked, warehouse) == 25


def test_sale_of_100_fails_with_insufficient_stock(stocked, warehouse):
    order = new_order(warehouse, [OrderLine(stocked, 100, Decimal("72000"))])
    with pytest.raises(InsufficientStockError) as exc:
        SalesService.complete_order(order)
    assert exc.value.available == 20 and exc.value.requested == 100
    order.refresh_from_db()
    assert order.status == SalesOrder.Status.PENDING
    assert qty(stocked, warehouse) == 20
    assert not Payment.objects.exists() and not Invoice.objects.exists()


def test_multi_line_failure_rolls_back_the_lines_that_were_fine(stocked, product2, warehouse):
    InventoryService.stock_in(product=product2, warehouse=warehouse, quantity=1)
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("1")), OrderLine(product2, 2, Decimal("1"))])
    with pytest.raises(InsufficientStockError):
        SalesService.complete_order(order)
    assert qty(stocked, warehouse) == 20 and qty(product2, warehouse) == 1


def test_complete_creates_payment_and_invoice(stocked, warehouse):
    order = new_order(warehouse, [OrderLine(stocked, 1, Decimal("72000"))], discount=Decimal("2000"))
    order = SalesService.complete_order(order)  # returns the fresh, locked instance
    payment = order.payments.get()
    assert payment.amount == Decimal("70000.00") and payment.method == "cash" and payment.status == "completed"
    assert order.invoice.invoice_number == f"INV-{order.completed_at.year}-{order.pk:06d}"


def test_complete_twice_is_rejected_and_deducts_once(stocked, warehouse):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("1"))])
    SalesService.complete_order(order)
    with pytest.raises(InvalidStateError):
        SalesService.complete_order(order)
    assert qty(stocked, warehouse) == 15


def test_cancel_completed_sale_restores_stock_exactly_once(stocked, warehouse, manager_user):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("72000"))])
    SalesService.complete_order(order)
    assert qty(stocked, warehouse) == 15
    SalesService.cancel_order(order, user=manager_user)
    assert qty(stocked, warehouse) == 20
    with pytest.raises(InvalidStateError):
        SalesService.cancel_order(order, user=manager_user)
    assert qty(stocked, warehouse) == 20  # not 25
    order.refresh_from_db()
    assert order.status == "cancelled" and order.cancelled_at
    assert order.payments.get().status == "refunded"
    assert order.invoice.status == "void"
    restock = StockTransaction.objects.get(reference=order.number, transaction_type="sale_cancel")
    assert restock.quantity_change == 5


def test_cancel_pending_sale_does_not_touch_stock(stocked, warehouse, sales_user):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("1"))])
    SalesService.cancel_order(order, user=sales_user)
    assert qty(stocked, warehouse) == 20
    assert not StockTransaction.objects.filter(reference=order.number).exists()


def test_sales_staff_cannot_cancel_a_completed_sale(stocked, warehouse, sales_user):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("1"))])
    SalesService.complete_order(order)
    with pytest.raises(PermissionDenied):
        SalesService.cancel_order(order, user=sales_user)
    assert qty(stocked, warehouse) == 15


def test_cost_snapshot_is_taken_at_completion(stocked, warehouse):
    order = new_order(warehouse, [OrderLine(stocked, 1, Decimal("72000"))])
    stocked.purchase_price = Decimal("65000")
    stocked.save()
    SalesService.complete_order(order)
    assert order.items.get().unit_cost == Decimal("65000.00")


@pytest.mark.parametrize("kwargs", [
    {"discount": Decimal("-1")},
    {"discount": Decimal("999999")},
])
def test_invalid_discounts(stocked, warehouse, kwargs):
    with pytest.raises(DomainError):
        new_order(warehouse, [OrderLine(stocked, 1, Decimal("100"))], **kwargs)


def test_inactive_product_cannot_be_sold(stocked, warehouse):
    stocked.is_active = False
    stocked.save()
    with pytest.raises(DomainError):
        new_order(warehouse, [OrderLine(stocked, 1, Decimal("1"))])


def test_edit_pending_order_only(stocked, product2, warehouse):
    order = new_order(warehouse, [OrderLine(stocked, 1, Decimal("100"))])
    SalesService.update_order(order, warehouse=warehouse, lines=[OrderLine(product2, 3, Decimal("10"))],
                              discount=Decimal("5"), payment_method="card")
    order.refresh_from_db()
    assert (order.subtotal, order.total_amount, order.payment_method) == (Decimal("30.00"), Decimal("25.00"), "card")
    InventoryService.stock_in(product=product2, warehouse=warehouse, quantity=5)
    SalesService.complete_order(order, payment_method="cash")
    with pytest.raises(InvalidStateError):
        SalesService.update_order(order, warehouse=warehouse, lines=[OrderLine(product2, 1, Decimal("1"))])


# ------------------------------------------------------------- payments
def test_cash_needs_no_reference(stocked, warehouse):
    SalesService.complete_order(new_order(warehouse, [OrderLine(stocked, 1, Decimal("1"))]), payment_method="cash")


@pytest.mark.parametrize("method,reference,provider", [
    ("card", "", ""), ("card", "123", ""),
    ("bank_transfer", "", ""),
    ("mfs", "TX123456", ""), ("mfs", "TX123456", "PayPal"), ("mfs", "12", "bKash"),
])
def test_invalid_payment_details_roll_back_the_sale(stocked, warehouse, method, reference, provider):
    order = new_order(warehouse, [OrderLine(stocked, 5, Decimal("100"))])
    with pytest.raises(PaymentError):
        SalesService.complete_order(order, payment_method=method, reference=reference, provider=provider)
    assert qty(stocked, warehouse) == 20  # stock deduction was rolled back with the failed payment
    order.refresh_from_db()
    assert order.status == "pending" and not Payment.objects.exists()


@pytest.mark.parametrize("method,reference,provider", [
    ("card", "AUTH9988", ""), ("bank_transfer", "TRX-77", ""), ("mfs", "8F3K29LQ", "bKash"),
])
def test_valid_payment_methods(stocked, warehouse, method, reference, provider):
    order = new_order(warehouse, [OrderLine(stocked, 1, Decimal("100"))])
    SalesService.complete_order(order, payment_method=method, reference=reference, provider=provider)
    payment = order.payments.get()
    assert (payment.method, payment.reference, payment.provider) == (method, reference, provider)


def test_unknown_payment_method():
    with pytest.raises(PaymentError):
        get_processor("bitcoin")
