"""Domain exceptions raised by the service layer.

Views and API handlers translate these into user-facing messages / HTTP
responses, so services never need to know about HTTP.
"""


class DomainError(Exception):
    """Base class for business-rule violations."""

    code = "domain_error"


class InsufficientStockError(DomainError):
    code = "insufficient_stock"

    def __init__(self, product, available, requested):
        self.product = product
        self.available = available
        self.requested = requested
        super().__init__(
            f"Insufficient stock for {product.sku} ({product.name}): "
            f"{available} available, {requested} requested."
        )


class InvalidStateError(DomainError):
    """The operation is not allowed in the object's current status."""

    code = "invalid_state"


class PaymentError(DomainError):
    code = "payment_error"
