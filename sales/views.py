from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView

from core.views import DomainActionMixin, OrderEditView, PermMixin, SearchListView

from .forms import CompleteSaleForm, SalesLineFormSet, SalesOrderForm
from .models import Invoice, SalesOrder
from .services import SalesService


class SaleListView(SearchListView):
    permission_required = "sales.view_salesorder"
    model = SalesOrder
    template_name = "sales/sale_list.html"
    search_fields = ("number", "customer__name", "customer__phone")
    sort_fields = {"date": "created_at", "total": "total_amount", "number": "number"}

    def base_queryset(self):
        return SalesOrder.objects.select_related("customer", "warehouse")

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.GET.get("status")
        if status in SalesOrder.Status.values:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(statuses=SalesOrder.Status.choices, status=self.request.GET.get("status", ""))
        return ctx


class SaleDetailView(PermMixin, DetailView):
    permission_required = "sales.view_salesorder"
    template_name = "sales/sale_detail.html"

    def get_queryset(self):
        return SalesOrder.objects.select_related("customer", "warehouse", "created_by")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        order = self.object
        ctx["items"] = order.items.select_related("product")
        ctx["payments"] = order.payments.all()
        ctx["invoice"] = Invoice.objects.filter(order=order).first()
        ctx["complete_form"] = CompleteSaleForm(initial={"payment_method": order.payment_method})
        return ctx


class SaleFormMixin:
    form_class = SalesOrderForm
    formset_class = SalesLineFormSet
    cancel_url = "/sales/"

    def redirect_to(self, order):
        return redirect("sales:sale_detail", pk=order.pk)


class SaleCreateView(SaleFormMixin, OrderEditView):
    permission_required = "sales.add_salesorder"
    title = "New sales order"

    def save(self, request, form, lines):
        d = form.cleaned_data
        return SalesService.create_order(
            warehouse=d["warehouse"], lines=lines, user=request.user, customer=d["customer"],
            discount=d["discount_amount"], payment_method=d["payment_method"], notes=d["notes"],
        )


class SaleUpdateView(SaleFormMixin, OrderEditView):
    permission_required = "sales.change_salesorder"
    title = "Edit sales order"

    def get_object(self):
        return get_object_or_404(SalesOrder, pk=self.kwargs["pk"])

    def get_initial(self):
        o = self.object
        return {"customer": o.customer_id, "warehouse": o.warehouse_id, "payment_method": o.payment_method,
                "discount_amount": o.discount_amount, "notes": o.notes}

    def get_line_initial(self):
        return [{"product": i.product_id, "quantity": i.quantity, "unit_price": i.unit_price}
                for i in self.object.items.all()]

    def save(self, request, form, lines):
        d = form.cleaned_data
        return SalesService.update_order(
            self.object, warehouse=d["warehouse"], lines=lines, customer=d["customer"],
            discount=d["discount_amount"], payment_method=d["payment_method"], notes=d["notes"],
        )


class SaleCompleteView(PermMixin, DomainActionMixin, View):
    permission_required = "sales.complete_salesorder"
    http_method_names = ["post"]

    def post(self, request, pk):
        order = get_object_or_404(SalesOrder, pk=pk)
        form = CompleteSaleForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Please check the payment details.")
        else:
            d = form.cleaned_data
            self.run_action(
                request,
                lambda: SalesService.complete_order(
                    order, user=request.user, payment_method=d["payment_method"],
                    reference=d["reference"], provider=d["provider"],
                ),
                f"{order.number} completed. Stock deducted and invoice issued.",
            )
        return redirect("sales:sale_detail", pk=order.pk)


class SaleCancelView(PermMixin, DomainActionMixin, View):
    permission_required = "sales.change_salesorder"
    http_method_names = ["post"]

    def post(self, request, pk):
        order = get_object_or_404(SalesOrder, pk=pk)
        # PermissionDenied from the service (completed sale, no cancel right) -> 403.
        self.run_action(
            request, lambda: SalesService.cancel_order(order, user=request.user), f"{order.number} cancelled."
        )
        return redirect("sales:sale_detail", pk=order.pk)


class InvoiceView(PermMixin, DetailView):
    permission_required = "sales.view_invoice"
    template_name = "sales/invoice.html"
    context_object_name = "invoice"

    def get_object(self, queryset=None):
        return get_object_or_404(
            Invoice.objects.select_related("order", "order__customer", "order__warehouse"),
            order_id=self.kwargs["pk"],
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["items"] = self.object.order.items.select_related("product")
        ctx["payment"] = self.object.order.payments.order_by("-paid_at").first()
        return ctx
