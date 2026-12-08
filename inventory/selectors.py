"""Read-side queries for inventory (kept out of views)."""
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, Sum
from django.db.models.functions import Coalesce

from products.models import Product

from .models import Stock


def products_with_total_stock():
    """Active products annotated with ``total_stock`` across all warehouses.

    annotate() + Sum() produces ONE SQL query with a LEFT JOIN + GROUP BY, so
    listing 100 products does not run 100 stock queries (no N+1).
    Coalesce turns "no stock rows" (NULL) into 0.
    """
    return Product.objects.annotate(total_stock=Coalesce(Sum("stock_records__quantity"), 0))


def low_stock_products():
    """Active products whose total stock is at or below their minimum level.
    The F() expression compares two columns inside the database."""
    return (
        products_with_total_stock()
        .filter(is_active=True, total_stock__lte=F("min_stock_level"))
        .select_related("category")
        .order_by("total_stock", "name")
    )


def stock_levels():
    return Stock.objects.select_related("product", "product__category", "warehouse")


def inventory_value():
    """Total stock value at purchase cost: SUM(quantity * purchase_price)."""
    line_value = ExpressionWrapper(
        F("quantity") * F("product__purchase_price"),
        output_field=DecimalField(max_digits=16, decimal_places=2),
    )
    return Stock.objects.aggregate(total=Coalesce(Sum(line_value), Decimal("0")))["total"]
