"""Payment strategies (polymorphism).

Every payment method is a subclass of ``PaymentProcessor`` that implements
``validate``. ``PaymentService`` talks only to the abstract interface, so a new
method (e.g. a real gateway) is added by writing one new class and registering
it - the sales code does not change (open/closed principle).
"""
from abc import ABC, abstractmethod

from core.exceptions import PaymentError

from .models import SalesOrder

MFS_PROVIDERS = ("bKash", "Nagad", "Rocket", "Upay")


class PaymentProcessor(ABC):
    method = None

    @abstractmethod
    def validate(self, *, amount, reference, provider):
        """Raise PaymentError when the supplied details are unacceptable."""

    def normalise(self, reference, provider):
        return (reference or "").strip(), (provider or "").strip()


class CashPayment(PaymentProcessor):
    method = SalesOrder.PaymentMethod.CASH

    def validate(self, *, amount, reference, provider):
        return None  # nothing to verify for cash


class CardPayment(PaymentProcessor):
    method = SalesOrder.PaymentMethod.CARD

    def validate(self, *, amount, reference, provider):
        if len(reference) < 4:
            raise PaymentError("Card payments need the POS approval code (at least 4 characters).")


class BankTransferPayment(PaymentProcessor):
    method = SalesOrder.PaymentMethod.BANK_TRANSFER

    def validate(self, *, amount, reference, provider):
        if not reference:
            raise PaymentError("Bank transfers need the transfer reference number.")


class MobileFinancialServicePayment(PaymentProcessor):
    method = SalesOrder.PaymentMethod.MFS

    def validate(self, *, amount, reference, provider):
        if provider not in MFS_PROVIDERS:
            raise PaymentError(f"Choose a provider: {', '.join(MFS_PROVIDERS)}.")
        if len(reference) < 6:
            raise PaymentError("Enter the mobile-wallet transaction ID (at least 6 characters).")


_REGISTRY = {p.method: p for p in (
    CashPayment(), CardPayment(), BankTransferPayment(), MobileFinancialServicePayment(),
)}


def get_processor(method):
    try:
        return _REGISTRY[method]
    except KeyError:
        raise PaymentError(f"Unsupported payment method: {method!r}.")
