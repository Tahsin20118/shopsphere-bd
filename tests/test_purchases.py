from datetime import date
from decimal import Decimal

import pytest

from core.dto import OrderLine
from core.exceptions import DomainError, InvalidStateError
from inventory.models import StockTransaction
from inventory.services import InventoryService
from purchases.models import PurchaseOrder
from purchases.services import PurchaseService

pytestmark = pytest.mark.django_db


def make_order(supplier, warehouse, lines, submit=True, **kw):
    return PurchaseService.create_order(
        supplier=supplier, warehouse=warehouse, lines=lines, order_date=date(2026, 6, 1), submit=submit, **kw
    )


def test_totals_are_calculated(supplier, warehouse, product, product2):
    order = make_order(
        supplier, warehouse,
        [OrderLine(product, 2, Decimal("60000")), OrderLine(product2, 10, Decimal("450.50"))],
        shipping_cost=Decimal("1000"),
    )
    assert order.subtotal == Decimal("124505.00")
    assert order.total == Decimal("125505.00")
    assert order.number == f"PO-{order.pk:06d}"
    assert order.status == PurchaseOrder.Status.PENDING


def test_receiving_adds_stock_20_to_30(stocked, supplier, warehouse):
    order = make_order(supplier, warehouse, [OrderLine(stocked, 10, Decimal("61000"))])
    PurchaseService.receive(order)
    assert InventoryService.available(stocked, warehouse) == 30
    order.refresh_from_db()
    assert order.status == PurchaseOrder.Status.RECEIVED and order.received_at
    tx = StockTransaction.objects.filter(reference=order.number).get()
    assert (tx.transaction_type, tx.quantity_change, tx.quantity_after) == ("purchase", 10, 30)
    stocked.refresh_from_db()
    assert stocked.purchase_price == Decimal("61000.00")  # last cost


def test_receiving_twice_is_rejected_and_stock_unchanged(stocked, supplier, warehouse):
    order = make_order(supplier, warehouse, [OrderLine(stocked, 10, Decimal("60000"))])
    PurchaseService.receive(order)
    with pytest.raises(InvalidStateError):
        PurchaseService.receive(order)  # the stale in-memory object still says "pending"
    assert InventoryService.available(stocked, warehouse) == 30


def test_draft_must_be_submitted_before_receiving(stocked, supplier, warehouse):
    order = make_order(supplier, warehouse, [OrderLine(stocked, 1, Decimal("1"))], submit=False)
    with pytest.raises(InvalidStateError):
        PurchaseService.receive(order)
    PurchaseService.submit(order)
    PurchaseService.receive(order)
    assert InventoryService.available(stocked, warehouse) == 21


def test_receive_failure_rolls_back_everything(monkeypatch, product, product2, supplier, warehouse):
    order = make_order(supplier, warehouse, [OrderLine(product, 5, Decimal("1")), OrderLine(product2, 5, Decimal("1"))])
    real = InventoryService.record_movement.__func__
    calls = {"n": 0}

    def flaky(cls, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("disk full")
        return real(cls, **kwargs)

    monkeypatch.setattr(InventoryService, "record_movement", classmethod(flaky))
    with pytest.raises(RuntimeError):
        PurchaseService.receive(order)
    monkeypatch.undo()
    order.refresh_from_db()
    assert order.status == PurchaseOrder.Status.PENDING
    assert InventoryService.available(product, warehouse) == 0  # first line rolled back too
    assert not StockTransaction.objects.exists()


def test_cancel_rules(supplier, warehouse, product):
    order = make_order(supplier, warehouse, [OrderLine(product, 1, Decimal("5"))])
    PurchaseService.cancel(order)
    with pytest.raises(InvalidStateError):
        PurchaseService.receive(order)
    received = make_order(supplier, warehouse, [OrderLine(product, 1, Decimal("5"))])
    PurchaseService.receive(received)
    with pytest.raises(InvalidStateError):
        PurchaseService.cancel(received)


def test_edit_only_while_open(supplier, warehouse, product, product2):
    order = make_order(supplier, warehouse, [OrderLine(product, 1, Decimal("10"))])
    PurchaseService.update_order(
        order, supplier=supplier, warehouse=warehouse, order_date=date(2026, 6, 2),
        lines=[OrderLine(product2, 4, Decimal("25"))],
    )
    order.refresh_from_db()
    assert order.subtotal == Decimal("100.00") and order.items.count() == 1
    PurchaseService.receive(order)
    with pytest.raises(InvalidStateError):
        PurchaseService.update_order(order, supplier=supplier, warehouse=warehouse,
                                     order_date=date(2026, 6, 2), lines=[OrderLine(product, 1, Decimal("1"))])


@pytest.mark.parametrize("lines_factory", [
    lambda p: [],
    lambda p: [OrderLine(p, 0, Decimal("1"))],
    lambda p: [OrderLine(p, 1, Decimal("-1"))],
    lambda p: [OrderLine(p, 1, Decimal("1")), OrderLine(p, 2, Decimal("1"))],
])
def test_invalid_lines_rejected(lines_factory, supplier, warehouse, product):
    with pytest.raises(DomainError):
        make_order(supplier, warehouse, lines_factory(product))
    assert not PurchaseOrder.objects.exists()
