from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.db.models.functions import Coalesce

from .models import Customer


def customers_with_totals():
    """Customers annotated with completed-order count and total spent.

    The ``filter=Q(...)`` inside Sum/Count is a SQL conditional aggregate
    (SUM(...) FILTER (WHERE ...)), so cancelled/pending orders are excluded
    while all customers - even with no orders - still appear.
    """
    completed = Q(sales_orders__status="completed")
    return Customer.objects.annotate(
        order_count=Count("sales_orders", filter=completed, distinct=True),
        total_purchases=Coalesce(Sum("sales_orders__total_amount", filter=completed), Decimal("0")),
    )
