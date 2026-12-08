from django.urls import reverse_lazy
from django.views.generic import DetailView

from core.views import CreateRecordView, PermMixin, ProtectedDeleteView, SearchListView, UpdateRecordView
from sales.models import SalesOrder

from .forms import CustomerForm
from .models import Customer
from .selectors import customers_with_totals


class CustomerListView(SearchListView):
    permission_required = "customers.view_customer"
    model = Customer
    template_name = "customers/customer_list.html"
    search_fields = ("name", "phone", "email", "address")
    sort_fields = {"name": "name", "total": "total_purchases", "orders": "order_count"}

    def base_queryset(self):
        return customers_with_totals().order_by("name")


class CustomerDetailView(PermMixin, DetailView):
    permission_required = "customers.view_customer"
    template_name = "customers/customer_detail.html"

    def get_queryset(self):
        return customers_with_totals()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["orders"] = (
            SalesOrder.objects.filter(customer=self.object).select_related("warehouse")[:25]
        )
        ctx["warranties"] = self.object.warranties.select_related("product")[:10]
        ctx["service_requests"] = self.object.service_requests.all()[:10]
        return ctx


class CustomerCreateView(CreateRecordView):
    permission_required = "customers.add_customer"
    model = Customer
    form_class = CustomerForm
    title = "Add customer"
    success_message = "Customer created."
    success_url = reverse_lazy("customers:customer_list")
    cancel_url = success_url


class CustomerUpdateView(UpdateRecordView):
    permission_required = "customers.change_customer"
    model = Customer
    form_class = CustomerForm
    title = "Edit customer"
    success_message = "Customer updated."
    success_url = reverse_lazy("customers:customer_list")
    cancel_url = success_url


class CustomerDeleteView(ProtectedDeleteView):
    permission_required = "customers.delete_customer"
    model = Customer
    success_url = reverse_lazy("customers:customer_list")
