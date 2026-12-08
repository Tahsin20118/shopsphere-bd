from django import forms
from django.forms import formset_factory
from django.utils import timezone

from core.forms import BaseOrderLineFormSet, BootstrapForm, OrderLineForm
from core.widgets import DateInput
from inventory.models import Warehouse
from suppliers.models import Supplier


class PurchaseOrderForm(BootstrapForm):
    supplier = forms.ModelChoiceField(Supplier.objects.filter(is_active=True))
    warehouse = forms.ModelChoiceField(
        Warehouse.objects.filter(is_active=True), label="Receiving warehouse"
    )
    order_date = forms.DateField(widget=DateInput(), initial=timezone.localdate)
    expected_date = forms.DateField(widget=DateInput(), required=False)
    shipping_cost = forms.DecimalField(
        min_value=0, max_digits=12, decimal_places=2, initial=0,
        widget=forms.NumberInput(attrs={"data-total-effect": "plus", "step": "0.01"}),
    )
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)


class PurchaseLineForm(OrderLineForm):
    price_attr = "purchase_price"
    price_label = "Unit cost (৳)"


PurchaseLineFormSet = formset_factory(
    PurchaseLineForm, formset=BaseOrderLineFormSet, extra=1, can_delete=True
)
