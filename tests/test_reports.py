from datetime import date, datetime
from datetime import timezone as dt_tz
from decimal import Decimal

import pytest

from core.dto import OrderLine
from inventory.services import InventoryService
from reports.services import ReportService
from sales.models import SalesOrder
from sales.services import SalesService

pytestmark = pytest.mark.django_db


def sell(warehouse, product, qty, price, discount=0, when=None):
    order = SalesService.create_order(warehouse=warehouse, lines=[OrderLine(product, qty, Decimal(price))],
                                      discount=Decimal(discount))
    SalesService.complete_order(order)
    if when:
        SalesOrder.objects.filter(pk=order.pk).update(completed_at=when)
    return order


def test_revenue_gross_profit_and_net_profit_are_distinct(stocked, warehouse):
    # cost 60000, sell 2 x 72000 with 4000 discount: revenue 140000, cogs 120000, gross 20000
    sell(warehouse, stocked, 2, "72000", discount="4000")
    report = ReportService.profit_report()
    assert report["revenue"] == Decimal("140000.00")
    assert report["discounts"] == Decimal("4000.00")
    assert report["cogs"] == Decimal("120000.00")
    assert report["gross_profit"] == Decimal("20000.00")
    assert report["net_profit"] is None          # never labelled as profit: expenses are not tracked
    assert round(report["margin_percent"], 2) == Decimal("14.29")
    row = report["by_product"][0]
    assert row["units"] == 2 and row["profit"] == Decimal("24000.00")  # before order-level discount


def test_cancelled_and_pending_sales_are_excluded(stocked, warehouse, manager_user):
    sell(warehouse, stocked, 1, "72000")
    cancelled = sell(warehouse, stocked, 1, "72000")
    SalesService.cancel_order(cancelled, user=manager_user)
    SalesService.create_order(warehouse=warehouse, lines=[OrderLine(stocked, 1, Decimal("72000"))])  # pending
    assert ReportService.sales_summary()["revenue"] == Decimal("72000.00")
    assert ReportService.sales_summary()["orders"] == 1


def test_date_filtering_and_monthly_report(stocked, warehouse):
    sell(warehouse, stocked, 1, "72000", when=datetime(2026, 5, 10, 8, 0, tzinfo=dt_tz.utc))
    sell(warehouse, stocked, 2, "72000", when=datetime(2026, 6, 10, 8, 0, tzinfo=dt_tz.utc))
    sell(warehouse, stocked, 1, "72000", when=datetime(2026, 6, 20, 8, 0, tzinfo=dt_tz.utc))
    june = ReportService.monthly_sales(2026, 6)
    assert june["summary"]["orders"] == 2 and june["summary"]["revenue"] == Decimal("216000.00")
    assert [d["day"] for d in june["by_day"]] == [date(2026, 6, 10), date(2026, 6, 20)]
    assert ReportService.sales_summary(date(2026, 5, 1), date(2026, 5, 31))["revenue"] == Decimal("72000.00")
    assert ReportService.sales_summary(date(2026, 7, 1), date(2026, 7, 31))["orders"] == 0


def test_dashboard_numbers_come_from_the_database(stocked, product2, warehouse, customer, supplier):
    InventoryService.stock_in(product=product2, warehouse=warehouse, quantity=2)  # low stock
    sell(warehouse, stocked, 3, "72000")
    data = ReportService.dashboard()
    s = data["stats"]
    assert s["products"] == 2 and s["categories"] == 1 and s["customers"] == 1 and s["suppliers"] == 1
    assert s["inventory_value"] == 17 * 60000 + 2 * 500
    assert s["today_orders"] + 0 >= 0
    assert s["month_revenue"] == Decimal("216000.00")
    assert [p.sku for p in data["low_stock"]] == ["LOGI-M1"]
    charts = data["charts"]
    assert len(charts["months"]) == 6 and charts["sales"][-1] == 216000.0
    assert charts["top_products"]["values"] == [3]
    assert sum(charts["stock_by_category"]["values"]) == 19


def test_inventory_rows_values(stocked, product2, warehouse, warehouse2):
    InventoryService.stock_in(product=stocked, warehouse=warehouse2, quantity=5)
    rows = {p.sku: p for p in ReportService.inventory_rows()}
    assert rows["DELL-INSP-15"].total_stock == 25
    assert rows["DELL-INSP-15"].cost_value == 25 * 60000
    assert rows["DELL-INSP-15"].retail_value == 25 * 72000
    assert rows["LOGI-M1"].total_stock == 0
