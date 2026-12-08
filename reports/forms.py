from django import forms

from core.forms import BootstrapForm
from core.widgets import DateInput


class DateRangeForm(BootstrapForm):
    start = forms.DateField(widget=DateInput(), required=False, label="From")
    end = forms.DateField(widget=DateInput(), required=False, label="To")

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start"), cleaned.get("end")
        if start and end and start > end:
            raise forms.ValidationError("The start date must not be after the end date.")
        return cleaned


class SingleDateForm(BootstrapForm):
    date = forms.DateField(widget=DateInput(), required=False)


class MonthForm(BootstrapForm):
    year = forms.IntegerField(min_value=2000, max_value=2100)
    month = forms.IntegerField(min_value=1, max_value=12)
