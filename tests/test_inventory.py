import threading

import pytest
from django.db import IntegrityError, connection

from core.dto import OrderLine
from core.exceptions import DomainError, InsufficientStockError
from inventory.models import Stock, StockTransaction
from inventory.selectors import inventory_value, low_stock_products
from inventory.services import InventoryService
from sales.models import SalesOrder
from sales.services import SalesService

pytestmark = pytest.mark.django_db


def qty(product, warehouse):
    return InventoryService.available(product, warehouse)


def test_stock_in_creates_ledger_row(product, warehouse):
    tx = InventoryService.stock_in(product=product, warehouse=warehouse, quantity=10)
    assert qty(product, warehouse) == 10
    assert (tx.quantity_change, tx.quantity_after) == (10, 10)
    assert tx.transaction_type == StockTransaction.Type.STOCK_IN


def test_stock_out_reduces_quantity(stocked, warehouse):
    InventoryService.stock_out(product=stocked, warehouse=warehouse, quantity=5)
    assert qty(stocked, warehouse) == 15


def test_stock_out_insufficient_raises_and_changes_nothing(stocked, warehouse):
    before = StockTransaction.objects.count()
    with pytest.raises(InsufficientStockError):
        InventoryService.stock_out(product=stocked, warehouse=warehouse, quantity=21)
    assert qty(stocked, warehouse) == 20
    assert StockTransaction.objects.count() == before


@pytest.mark.parametrize("bad", [0, -3, None])
def test_non_positive_quantities_rejected(product, warehouse, bad):
    with pytest.raises(DomainError):
        InventoryService.stock_in(product=product, warehouse=warehouse, quantity=bad)


def test_adjustment_sets_counted_quantity(stocked, warehouse):
    tx = InventoryService.adjust_to(product=stocked, warehouse=warehouse, new_quantity=17, reason="stock-take")
    assert qty(stocked, warehouse) == 17
    assert tx.quantity_change == -3 and tx.transaction_type == StockTransaction.Type.ADJUSTMENT


def test_adjustment_refuses_negative_and_missing_reason(stocked, warehouse):
    with pytest.raises(DomainError):
        InventoryService.adjust_to(product=stocked, warehouse=warehouse, new_quantity=-1, reason="x")
    with pytest.raises(DomainError):
        InventoryService.adjust_to(product=stocked, warehouse=warehouse, new_quantity=5, reason="  ")
    with pytest.raises(DomainError):
        InventoryService.adjust_to(product=stocked, warehouse=warehouse, new_quantity=20, reason="same")
    assert qty(stocked, warehouse) == 20


def test_transfer_moves_stock_with_linked_ledger_rows(stocked, warehouse, warehouse2):
    out_tx, in_tx = InventoryService.transfer(
        product=stocked, from_warehouse=warehouse, to_warehouse=warehouse2, quantity=8
    )
    assert qty(stocked, warehouse) == 12 and qty(stocked, warehouse2) == 8
    assert out_tx.transfer_group == in_tx.transfer_group is not None
    assert (out_tx.quantity_change, in_tx.quantity_change) == (-8, 8)


def test_transfer_insufficient_rolls_back_completely(stocked, warehouse, warehouse2):
    before = StockTransaction.objects.count()
    with pytest.raises(InsufficientStockError):
        InventoryService.transfer(product=stocked, from_warehouse=warehouse, to_warehouse=warehouse2, quantity=99)
    assert qty(stocked, warehouse) == 20 and qty(stocked, warehouse2) == 0
    assert StockTransaction.objects.count() == before


def test_transfer_to_same_warehouse_rejected(stocked, warehouse):
    with pytest.raises(DomainError):
        InventoryService.transfer(product=stocked, from_warehouse=warehouse, to_warehouse=warehouse, quantity=1)


def test_ledger_is_immutable(stocked):
    tx = StockTransaction.objects.first()
    tx.note = "tamper"
    with pytest.raises(ValueError):
        tx.save()
    with pytest.raises(ValueError):
        tx.delete()


def test_database_refuses_negative_stock(stocked, warehouse):
    with pytest.raises(IntegrityError):
        Stock.objects.filter(product=stocked, warehouse=warehouse).update(quantity=-1)


def test_stock_balance_always_equals_ledger_sum(stocked, warehouse, warehouse2):
    InventoryService.stock_out(product=stocked, warehouse=warehouse, quantity=3)
    InventoryService.transfer(product=stocked, from_warehouse=warehouse, to_warehouse=warehouse2, quantity=5)
    InventoryService.adjust_to(product=stocked, warehouse=warehouse2, new_quantity=9, reason="count")
    for wh in (warehouse, warehouse2):
        ledger = sum(StockTransaction.objects.filter(product=stocked, warehouse=wh).values_list("quantity_change", flat=True))
        assert ledger == qty(stocked, wh)


def test_low_stock_and_inventory_value(product, product2, warehouse):
    InventoryService.stock_in(product=product, warehouse=warehouse, quantity=10)  # above min 3
    InventoryService.stock_in(product=product2, warehouse=warehouse, quantity=2)   # below min 5
    low = list(low_stock_products())
    assert [p.sku for p in low] == ["LOGI-M1"]
    assert inventory_value() == 10 * 60000 + 2 * 500


@pytest.mark.django_db(transaction=True)
def test_concurrent_sales_cannot_oversell(product, warehouse):
    """Two simultaneous sales of 8 from a stock of 10: exactly one may succeed.
    select_for_update() serialises them; without the lock both could pass."""
    InventoryService.stock_in(product=product, warehouse=warehouse, quantity=10)
    orders = [
        SalesService.create_order(warehouse=warehouse, lines=[OrderLine(product, 8, product.selling_price)])
        for _ in range(2)
    ]
    results = []
    barrier = threading.Barrier(2)

    def worker(order):
        try:
            barrier.wait()
            SalesService.complete_order(order)
            results.append("ok")
        except InsufficientStockError:
            results.append("insufficient")
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(o,)) for o in orders]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["insufficient", "ok"]
    assert qty(product, warehouse) == 2
    assert SalesOrder.objects.filter(status="completed").count() == 1
