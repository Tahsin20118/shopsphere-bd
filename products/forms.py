from django import forms

from core.forms import BootstrapForm, BootstrapModelForm

from .models import Category, Product


class CategoryForm(BootstrapModelForm):
    class Meta:
        model = Category
        fields = ["name", "parent", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:  # a category cannot be moved under itself/its children
            self.fields["parent"].queryset = Category.objects.exclude(
                pk__in=self.instance.descendant_ids()
            )


class ProductForm(BootstrapModelForm):
    class Meta:
        model = Product
        fields = [
            "name", "sku", "barcode", "category", "brand", "description",
            "purchase_price", "selling_price", "min_stock_level", "image", "is_active",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}

    def clean_sku(self):
        return self.cleaned_data["sku"].strip().upper()  # so duplicates are detected case-insensitively

    def clean_barcode(self):
        return (self.cleaned_data.get("barcode") or "").strip() or None


class ProductFilterForm(BootstrapForm):
    q = forms.CharField(required=False, label="Search")
