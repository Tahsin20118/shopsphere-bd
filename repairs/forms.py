from django import forms

from accounts.models import User
from core.forms import BootstrapForm, BootstrapModelForm

from .models import ServiceRequest
from .services import RepairService


class ServiceRequestForm(BootstrapModelForm):
    class Meta:
        model = ServiceRequest
        fields = ["customer", "product", "device_name", "serial_number", "problem_description",
                  "technician", "estimated_cost", "notes"]
        widgets = {"problem_description": forms.Textarea(attrs={"rows": 3}),
                   "notes": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["technician"].queryset = User.objects.filter(is_active=True)
        self.fields["technician"].label_from_instance = lambda u: f"{u.display_name} ({u.get_role_display()})"


class ServiceStatusForm(BootstrapForm):
    status = forms.ChoiceField(label="Move to")
    final_cost = forms.DecimalField(min_value=0, max_digits=12, decimal_places=2, required=False,
                                    help_text="Required when marking the repair completed.")
    note = forms.CharField(max_length=255, required=False)

    def __init__(self, *args, service_request, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [(s.value, s.label) for s in RepairService.allowed_next(service_request)]
