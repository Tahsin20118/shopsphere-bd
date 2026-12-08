"""ReportService: all dashboard numbers and report queries.

Every figure is computed by the database (aggregate/annotate), never by
looping over rows in Python. Money terms are kept distinct:

* revenue        = what customers paid (order totals, after discounts)
* gross profit   = revenue - cost of goods sold (estimated, see below)
* net profit     = gross profit - operating expenses. The system does not
                   track expenses, so net profit is NOT calculated.

Cost of goods sold uses ``SalesItem.unit_cost``, a snapshot of the product's
purchase price taken when the sale completed, so it is an *estimate* based on
the latest supplier cost, not true FIFO/average costing.
"""
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce, TruncDate, TruncMonth
from django.utils import timezone

from customers.models import Customer
from inventory.models import Stock
from inventory.selectors import inventory_value, low_stock_products
from products.models import Category, Product
from purchases.models import PurchaseOrder
from repairs.models import ServiceRequest
from sales.models import SalesItem, SalesOrder
from suppliers.models import Supplier

ZERO = Decimal("0")
MONEY = DecimalField(max_digits=16, decimal_places=2)


def _money_sum(expr):
    return Coalesce(Sum(expr), ZERO, output_field=MONEY)


def line_amount(qty_field, price_field):
    return ExpressionWrapper(F(qty_field) * F(price_field), output_field=MONEY)


class ReportService:
    # ---------------------------------------------------------------- sales
    @staticmethod
    def completed_sales(start=None, end=None):
        qs = SalesOrder.objects.filter(status=SalesOrder.Status.COMPLETED)
        if start:
            qs = qs.filter(completed_at__date__gte=start)
        if end:
            qs = qs.filter(completed_at__date__lte=end)
        return qs

    @classmethod
    def sales_summary(cls, start=None, end=None):
        agg = cls.completed_sales(start, end).aggregate(
            orders=Count("id"),
            gross_sales=_money_sum("subtotal"),
            discounts=_money_sum("discount_amount"),
            revenue=_money_sum("total_amount"),
        )
        agg["average_order"] = (agg["revenue"] / agg["orders"]) if agg["orders"] else ZERO
        return agg

    @classmethod
    def sales_by_day(cls, start, end):
        return list(
            cls.completed_sales(start, end)
            .annotate(day=TruncDate("completed_at"))
            .values("day")
            .annotate(orders=Count("id"), revenue=_money_sum("total_amount"))
            .order_by("day")
        )

    @classmethod
    def sales_list(cls, start, end):
        return (
            cls.completed_sales(start, end)
            .select_related("customer", "warehouse", "invoice")
            .order_by("completed_at")
        )

    @classmethod
    def monthly_sales(cls, year, month):
        start = date(year, month, 1)
        end = (start.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return {
            "start": start, "end": end,
            "summary": cls.sales_summary(start, end),
            "by_day": cls.sales_by_day(start, end),
        }

    # ------------------------------------------------------------ purchases
    @staticmethod
    def purchases(start=None, end=None):
        qs = PurchaseOrder.objects.select_related("supplier", "warehouse")
        if start:
            qs = qs.filter(order_date__gte=start)
        if end:
            qs = qs.filter(order_date__lte=end)
        return qs

    @classmethod
    def purchase_summary(cls, start=None, end=None):
        qs = cls.purchases(start, end)
        received = qs.filter(status=PurchaseOrder.Status.RECEIVED)
        return {
            "orders": qs.count(),
            "received_orders": received.count(),
            "received_value": received.aggregate(v=_money_sum("total"))["v"],
            "open_value": qs.filter(status__in=[PurchaseOrder.Status.DRAFT, PurchaseOrder.Status.PENDING])
            .aggregate(v=_money_sum("total"))["v"],
        }

    # ------------------------------------------------------------ inventory
    @staticmethod
    def inventory_rows():
        """One row per product: total quantity, cost value and retail value.

        Sum(F*F) multiplies quantity by price per stock row inside SQL; the
        GROUP BY product gives one result row per product (single query).
        """
        return (
            Product.objects.select_related("category")
            .annotate(
                total_stock=Coalesce(Sum("stock_records__quantity"), 0),
                cost_value=Coalesce(
                    Sum(line_amount("stock_records__quantity", "purchase_price")), ZERO, output_field=MONEY
                ),
                retail_value=Coalesce(
                    Sum(line_amount("stock_records__quantity", "selling_price")), ZERO, output_field=MONEY
                ),
            )
            .order_by("category__name", "name")
        )

    @staticmethod
    def low_stock():
        return low_stock_products()

    # --------------------------------------------------------------- profit
    @classmethod
    def profit_report(cls, start=None, end=None):
        summary = cls.sales_summary(start, end)
        items = SalesItem.objects.filter(order__status=SalesOrder.Status.COMPLETED)
        if start:
            items = items.filter(order__completed_at__date__gte=start)
        if end:
            items = items.filter(order__completed_at__date__lte=end)
        cogs = items.aggregate(v=_money_sum(line_amount("quantity", "unit_cost")))["v"]
        by_product = list(
            items.values("product__sku", "product__name")
            .annotate(
                units=Sum("quantity"),
                sales=_money_sum(line_amount("quantity", "unit_price")),
                cost=_money_sum(line_amount("quantity", "unit_cost")),
            )
            .annotate(profit=F("sales") - F("cost"))
            .order_by("-profit")
        )
        gross_profit = summary["revenue"] - cogs
        return {
            "revenue": summary["revenue"],
            "discounts": summary["discounts"],
            "cogs": cogs,
            "gross_profit": gross_profit,
            "margin_percent": (gross_profit / summary["revenue"] * 100) if summary["revenue"] else ZERO,
            "net_profit": None,  # requires expense data the system does not track
            "by_product": by_product,
        }

    # ------------------------------------------------------------ dashboard
    @staticmethod
    def _last_months(today, count):
        months, year, month = [], today.year, today.month
        for _ in range(count):
            months.append(date(year, month, 1))
            month -= 1
            if month == 0:
                year, month = year - 1, 12
        return list(reversed(months))

    @classmethod
    def dashboard(cls, today=None, months=6):
        today = today or timezone.localdate()
        month_start = today.replace(day=1)
        today_sales = cls.sales_summary(today, today)
        month_sales = cls.sales_summary(month_start, today)
        open_statuses = [ServiceRequest.Status.COMPLETED, ServiceRequest.Status.DELIVERED]

        stats = {
            "products": Product.objects.filter(is_active=True).count(),
            "categories": Category.objects.count(),
            "customers": Customer.objects.count(),
            "suppliers": Supplier.objects.filter(is_active=True).count(),
            "inventory_value": inventory_value(),
            "today_revenue": today_sales["revenue"],
            "today_orders": today_sales["orders"],
            "month_revenue": month_sales["revenue"],
            "month_orders": month_sales["orders"],
            "pending_services": ServiceRequest.objects.exclude(status__in=open_statuses).count(),
        }
        return {
            "stats": stats,
            "low_stock": list(low_stock_products()[:8]),
            "low_stock_count": low_stock_products().count(),
            "recent_purchases": PurchaseOrder.objects.select_related("supplier")[:5],
            "recent_sales": SalesOrder.objects.select_related("customer")[:5],
            "charts": cls.chart_data(today, months),
        }

    @classmethod
    def chart_data(cls, today, months=6):
        starts = cls._last_months(today, months)
        first = starts[0]
        sales = {
            row["m"].date() if hasattr(row["m"], "date") else row["m"]: row["v"]
            for row in SalesOrder.objects.filter(
                status=SalesOrder.Status.COMPLETED, completed_at__date__gte=first
            )
            .annotate(m=TruncMonth("completed_at"))
            .values("m").annotate(v=_money_sum("total_amount"))
        }
        purchases = {
            row["m"].date() if hasattr(row["m"], "date") else row["m"]: row["v"]
            for row in PurchaseOrder.objects.filter(
                status=PurchaseOrder.Status.RECEIVED, received_at__date__gte=first
            )
            .annotate(m=TruncMonth("received_at"))
            .values("m").annotate(v=_money_sum("total"))
        }
        top = (
            SalesItem.objects.filter(order__status=SalesOrder.Status.COMPLETED)
            .values("product__name").annotate(units=Sum("quantity")).order_by("-units")[:5]
        )
        by_category = (
            Stock.objects.values(category=F("product__category__name"))
            .annotate(units=Sum("quantity")).filter(units__gt=0).order_by("-units")
        )
        return {
            "months": [m.strftime("%b %Y") for m in starts],
            "sales": [float(sales.get(m, 0)) for m in starts],
            "purchases": [float(purchases.get(m, 0)) for m in starts],
            "top_products": {"labels": [r["product__name"] for r in top], "values": [r["units"] for r in top]},
            "stock_by_category": {
                "labels": [r["category"] for r in by_category], "values": [r["units"] for r in by_category]
            },
        }
