from django import forms

from core.forms import BootstrapForm, BootstrapModelForm
from products.models import Product

from .models import StockTransaction, Warehouse


class WarehouseForm(BootstrapModelForm):
    class Meta:
        model = Warehouse
        fields = ["name", "code", "address", "city", "is_active"]

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


def _products():
    return forms.ModelChoiceField(Product.objects.filter(is_active=True).order_by("name"))


def _warehouses(label="Warehouse"):
    return forms.ModelChoiceField(Warehouse.objects.filter(is_active=True), label=label)


class StockMovementForm(BootstrapForm):
    """Manual stock-in / stock-out."""

    product = _products()
    warehouse = _warehouses()
    quantity = forms.IntegerField(min_value=1)
    reference = forms.CharField(required=False, max_length=40, label="Reference (invoice, challan...)")
    note = forms.CharField(required=False, max_length=255)


class StockAdjustmentForm(BootstrapForm):
    product = _products()
    warehouse = _warehouses()
    new_quantity = forms.IntegerField(min_value=0, label="Counted quantity")
    reason = forms.CharField(max_length=255, help_text="Required for the audit trail (e.g. stock-take, damaged).")


class StockTransferForm(BootstrapForm):
    product = _products()
    from_warehouse = _warehouses("From warehouse")
    to_warehouse = _warehouses("To warehouse")
    quantity = forms.IntegerField(min_value=1)
    note = forms.CharField(required=False, max_length=255)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("from_warehouse") and cleaned.get("from_warehouse") == cleaned.get("to_warehouse"):
            raise forms.ValidationError("Source and destination warehouses must differ.")
        return cleaned


class MovementFilterForm(BootstrapForm):
    q = forms.CharField(required=False, label="Product / reference")
    warehouse = forms.ModelChoiceField(Warehouse.objects.all(), required=False, empty_label="All warehouses")
    type = forms.ChoiceField(
        choices=[("", "All types")] + list(StockTransaction.Type.choices), required=False
    )
