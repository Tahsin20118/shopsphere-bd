from django import forms
from django.utils import timezone

from core.forms import BootstrapModelForm
from core.widgets import DateInput

from .models import Warranty


class WarrantyForm(BootstrapModelForm):
    class Meta:
        model = Warranty
        fields = ["product", "customer", "sales_order", "serial_number", "purchase_date",
                  "duration_months", "is_void", "notes"]
        widgets = {"purchase_date": DateInput(), "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["purchase_date"].initial = timezone.localdate
        self.fields["sales_order"].required = False
        self.fields["customer"].required = False

    def clean_serial_number(self):
        return self.cleaned_data["serial_number"].strip().upper()  # so duplicates are caught case-insensitively

    def clean_purchase_date(self):
        value = self.cleaned_data["purchase_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("Purchase date cannot be in the future.")
        return value
