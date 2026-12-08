from django.db.models import Count, Sum
from django.urls import reverse_lazy
from django.views.generic import DetailView

from core.views import CreateRecordView, PermMixin, ProtectedDeleteView, SearchListView, UpdateRecordView
from purchases.models import PurchaseOrder

from .forms import SupplierForm
from .models import Supplier


class SupplierListView(SearchListView):
    permission_required = "suppliers.view_supplier"
    model = Supplier
    template_name = "suppliers/supplier_list.html"
    search_fields = ("company_name", "contact_person", "email", "phone", "city")
    sort_fields = {"name": "company_name", "city": "city"}


class SupplierDetailView(PermMixin, DetailView):
    permission_required = "suppliers.view_supplier"
    model = Supplier
    template_name = "suppliers/supplier_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        orders = PurchaseOrder.objects.filter(supplier=self.object)
        ctx["orders"] = orders.select_related("warehouse")[:25]
        ctx["totals"] = orders.filter(status=PurchaseOrder.Status.RECEIVED).aggregate(
            count=Count("id"), value=Sum("total")
        )
        return ctx


class SupplierCreateView(CreateRecordView):
    permission_required = "suppliers.add_supplier"
    model = Supplier
    form_class = SupplierForm
    title = "Add supplier"
    success_message = "Supplier created."
    success_url = reverse_lazy("suppliers:supplier_list")
    cancel_url = success_url


class SupplierUpdateView(UpdateRecordView):
    permission_required = "suppliers.change_supplier"
    model = Supplier
    form_class = SupplierForm
    title = "Edit supplier"
    success_message = "Supplier updated."
    success_url = reverse_lazy("suppliers:supplier_list")
    cancel_url = success_url


class SupplierDeleteView(ProtectedDeleteView):
    permission_required = "suppliers.delete_supplier"
    model = Supplier
    success_url = reverse_lazy("suppliers:supplier_list")
