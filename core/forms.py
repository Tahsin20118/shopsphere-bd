from decimal import Decimal

from django import forms

from .widgets import ProductSelect


class BootstrapFormMixin:
    """Adds Bootstrap 5 CSS classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_widgets()

    def style_widgets(self):
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css = "form-check-input"
            elif isinstance(widget, (forms.Select, forms.SelectMultiple)):
                css = "form-select"
            else:
                css = "form-control"
            widget.attrs["class"] = f'{widget.attrs.get("class", "")} {css}'.strip()


class BootstrapForm(BootstrapFormMixin, forms.Form):
    pass


class BootstrapModelForm(BootstrapFormMixin, forms.ModelForm):
    pass


class OrderLineForm(BootstrapFormMixin, forms.Form):
    """One product line of an order. Subclasses choose which product price is
    suggested (selling price for sales, purchase price for purchases)."""

    price_attr = "selling_price"
    price_label = "Unit price"

    product = forms.ModelChoiceField(queryset=None)
    quantity = forms.IntegerField(min_value=1, initial=1)
    unit_price = forms.DecimalField(min_value=Decimal("0"), max_digits=12, decimal_places=2)

    def __init__(self, *args, **kwargs):
        from products.models import Product

        super().__init__(*args, **kwargs)
        products = Product.objects.filter(is_active=True).order_by("name")
        self.fields["product"].queryset = products
        # Create widget with choices from the field
        field = self.fields["product"]
        self.fields["product"].widget = ProductSelect(
            choices=field.choices,
            prices={p.pk: getattr(p, self.price_attr) for p in products}
        )
        self.fields["unit_price"].label = self.price_label
        self.style_widgets()  # re-style the replaced widget


class BaseOrderLineFormSet(forms.BaseFormSet):
    """Requires at least one line and forbids the same product twice."""

    def clean(self):
        if any(self.errors):
            return
        seen = set()
        count = 0
        for form in self.forms:
            data = form.cleaned_data
            if not data or data.get("DELETE"):
                continue
            count += 1
            product = data["product"]
            if product.pk in seen:
                raise forms.ValidationError(
                    f"{product.name} appears more than once. Merge the quantities into one line."
                )
            seen.add(product.pk)
        if count == 0:
            raise forms.ValidationError("Add at least one product line.")


def order_lines_from_formset(formset):
    """Convert a validated line formset into service-layer OrderLine objects."""
    from .dto import OrderLine

    return [
        OrderLine(
            product=f.cleaned_data["product"],
            quantity=f.cleaned_data["quantity"],
            unit_price=f.cleaned_data["unit_price"],
        )
        for f in formset.forms
        if f.cleaned_data and not f.cleaned_data.get("DELETE")
    ]
