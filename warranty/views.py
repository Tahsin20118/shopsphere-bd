from django.urls import reverse_lazy
from django.views.generic import DetailView

from core.views import CreateRecordView, PermMixin, SearchListView, UpdateRecordView

from .forms import WarrantyForm
from .models import Warranty
from .services import WarrantyService


class WarrantyListView(SearchListView):
    """Doubles as the warranty lookup: search by serial, product, customer."""

    permission_required = "warranty.view_warranty"
    model = Warranty
    template_name = "warranty/warranty_list.html"
    search_fields = ("serial_number", "product__name", "product__sku", "customer__name", "customer__phone")
    sort_fields = {"expires": "expires_on", "serial": "serial_number", "purchased": "purchase_date"}

    def base_queryset(self):
        return Warranty.objects.select_related("product", "customer")

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.GET.get("status")
        if status in Warranty.Status.values:
            qs = WarrantyService.filter_by_status(qs, status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(
            statuses=Warranty.Status.choices, status=self.request.GET.get("status", ""),
            expiring_soon=WarrantyService.expiring_soon()[:5],
            expiring_count=WarrantyService.expiring_soon().count(),
        )
        return ctx


class WarrantyDetailView(PermMixin, DetailView):
    permission_required = "warranty.view_warranty"
    template_name = "warranty/warranty_detail.html"

    def get_queryset(self):
        return Warranty.objects.select_related("product", "customer", "sales_order")


class WarrantyCreateView(CreateRecordView):
    permission_required = "warranty.add_warranty"
    model = Warranty
    form_class = WarrantyForm
    title = "Register warranty"
    success_message = "Warranty registered."
    success_url = reverse_lazy("warranty:warranty_list")
    cancel_url = success_url


class WarrantyUpdateView(UpdateRecordView):
    permission_required = "warranty.change_warranty"
    model = Warranty
    form_class = WarrantyForm
    title = "Edit warranty"
    success_message = "Warranty updated."
    success_url = reverse_lazy("warranty:warranty_list")
    cancel_url = success_url
