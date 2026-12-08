from django import forms
from django.forms import formset_factory

from core.forms import BaseOrderLineFormSet, BootstrapForm, OrderLineForm
from customers.models import Customer
from inventory.models import Warehouse

from .models import SalesOrder
from .payments import MFS_PROVIDERS


class SalesOrderForm(BootstrapForm):
    customer = forms.ModelChoiceField(
        Customer.objects.all(), required=False, empty_label="Walk-in customer (guest)"
    )
    warehouse = forms.ModelChoiceField(Warehouse.objects.filter(is_active=True), label="Sell from")
    payment_method = forms.ChoiceField(choices=SalesOrder.PaymentMethod.choices)
    discount_amount = forms.DecimalField(
        label="Discount (৳)", min_value=0, max_digits=14, decimal_places=2, initial=0,
        widget=forms.NumberInput(attrs={"data-total-effect": "minus", "step": "0.01"}),
    )
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)


class SalesLineForm(OrderLineForm):
    price_attr = "selling_price"
    price_label = "Unit price (৳)"


SalesLineFormSet = formset_factory(SalesLineForm, formset=BaseOrderLineFormSet, extra=1, can_delete=True)


class CompleteSaleForm(BootstrapForm):
    """Payment details collected when a sale is completed."""

    payment_method = forms.ChoiceField(choices=SalesOrder.PaymentMethod.choices)
    provider = forms.ChoiceField(
        choices=[("", "—")] + [(p, p) for p in MFS_PROVIDERS], required=False, label="Wallet provider (MFS)"
    )
    reference = forms.CharField(
        required=False, max_length=60, label="Transaction / approval reference",
    )
