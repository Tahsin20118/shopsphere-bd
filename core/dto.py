from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class OrderLine:
    """One line of a purchase or sales order, as passed into a service.

    A small value object keeps services independent of forms and serializers:
    both the HTML views and the REST API build ``OrderLine`` lists.
    """

    product: object
    quantity: int
    unit_price: Decimal
