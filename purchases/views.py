from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import DetailView

from core.views import DomainActionMixin, OrderEditView, PermMixin, SearchListView

from .forms import PurchaseLineFormSet, PurchaseOrderForm
from .models import PurchaseOrder
from .services import PurchaseService


class PurchaseListView(SearchListView):
    permission_required = "purchases.view_purchaseorder"
    model = PurchaseOrder
    template_name = "purchases/purchase_list.html"
    search_fields = ("number", "supplier__company_name", "notes")
    sort_fields = {"date": "order_date", "total": "total", "number": "number"}

    def base_queryset(self):
        return PurchaseOrder.objects.select_related("supplier", "warehouse")

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.GET.get("status")
        if status in PurchaseOrder.Status.values:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(statuses=PurchaseOrder.Status.choices, status=self.request.GET.get("status", ""))
        return ctx


class PurchaseDetailView(PermMixin, DetailView):
    permission_required = "purchases.view_purchaseorder"
    template_name = "purchases/purchase_detail.html"

    def get_queryset(self):
        return PurchaseOrder.objects.select_related("supplier", "warehouse", "created_by", "received_by")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["items"] = self.object.items.select_related("product")
        return ctx


class PurchaseFormMixin:
    form_class = PurchaseOrderForm
    formset_class = PurchaseLineFormSet
    cancel_url = "/purchases/"

    def redirect_to(self, order):
        return redirect("purchases:purchase_detail", pk=order.pk)


class PurchaseCreateView(PurchaseFormMixin, OrderEditView):
    permission_required = "purchases.add_purchaseorder"
    title = "New purchase order"

    def save(self, request, form, lines):
        d = form.cleaned_data
        return PurchaseService.create_order(
            supplier=d["supplier"], warehouse=d["warehouse"], lines=lines, order_date=d["order_date"],
            expected_date=d["expected_date"], shipping_cost=d["shipping_cost"], notes=d["notes"],
            user=request.user, submit=request.POST.get("action") == "submit",
        )


class PurchaseUpdateView(PurchaseFormMixin, OrderEditView):
    permission_required = "purchases.change_purchaseorder"
    title = "Edit purchase order"

    def get_object(self):
        return get_object_or_404(PurchaseOrder, pk=self.kwargs["pk"])

    def get_initial(self):
        o = self.object
        return {"supplier": o.supplier_id, "warehouse": o.warehouse_id, "order_date": o.order_date,
                "expected_date": o.expected_date, "shipping_cost": o.shipping_cost, "notes": o.notes}

    def get_line_initial(self):
        return [{"product": i.product_id, "quantity": i.quantity, "unit_price": i.unit_cost}
                for i in self.object.items.all()]

    def save(self, request, form, lines):
        d = form.cleaned_data
        return PurchaseService.update_order(
            self.object, supplier=d["supplier"], warehouse=d["warehouse"], lines=lines,
            order_date=d["order_date"], expected_date=d["expected_date"],
            shipping_cost=d["shipping_cost"], notes=d["notes"],
        )


class PurchaseActionView(PermMixin, DomainActionMixin, View):
    """POST-only workflow buttons: submit / receive / cancel."""

    http_method_names = ["post"]
    action = None
    success_message = ""

    def post(self, request, pk):
        order = get_object_or_404(PurchaseOrder, pk=pk)
        service_call = getattr(PurchaseService, self.action)
        if self.action == "receive":
            run = lambda: service_call(order, user=request.user)
        else:
            run = lambda: service_call(order)
        self.run_action(request, run, self.success_message.format(number=order.number))
        return redirect("purchases:purchase_detail", pk=order.pk)


class PurchaseSubmitView(PurchaseActionView):
    permission_required = "purchases.change_purchaseorder"
    action = "submit"
    success_message = "{number} submitted to the supplier (pending)."


class PurchaseReceiveView(PurchaseActionView):
    permission_required = "purchases.receive_purchaseorder"
    action = "receive"
    success_message = "{number} received. Stock has been updated."


class PurchaseCancelView(PurchaseActionView):
    permission_required = "purchases.change_purchaseorder"
    action = "cancel"
    success_message = "{number} cancelled."
