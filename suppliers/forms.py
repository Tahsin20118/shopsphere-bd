from core.forms import BootstrapModelForm

from .models import Supplier


class SupplierForm(BootstrapModelForm):
    class Meta:
        model = Supplier
        fields = ["company_name", "contact_person", "email", "phone", "address", "city", "business_id", "is_active"]
