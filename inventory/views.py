from django.contrib import messages
from django.urls import reverse_lazy
from django.views.generic import DetailView, FormView, ListView

from core.exceptions import DomainError
from core.views import CreateRecordView, PermMixin, ProtectedDeleteView, SearchListView, UpdateRecordView

from .forms import StockAdjustmentForm, StockMovementForm, StockTransferForm, WarehouseForm
from .models import Stock, StockTransaction, Warehouse
from .selectors import low_stock_products, stock_levels
from .services import InventoryService


# ---------------------------------------------------------------- warehouses
class WarehouseListView(SearchListView):
    permission_required = "inventory.view_warehouse"
    model = Warehouse
    template_name = "inventory/warehouse_list.html"
    search_fields = ("name", "code", "city")


class WarehouseDetailView(PermMixin, DetailView):
    permission_required = "inventory.view_warehouse"
    model = Warehouse
    template_name = "inventory/warehouse_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["stock_rows"] = (
            Stock.objects.filter(warehouse=self.object, quantity__gt=0)
            .select_related("product").order_by("product__name")
        )
        return ctx


class WarehouseCreateView(CreateRecordView):
    permission_required = "inventory.add_warehouse"
    model = Warehouse
    form_class = WarehouseForm
    title = "Add warehouse"
    success_message = "Warehouse created."
    success_url = reverse_lazy("inventory:warehouse_list")
    cancel_url = success_url


class WarehouseUpdateView(UpdateRecordView):
    permission_required = "inventory.change_warehouse"
    model = Warehouse
    form_class = WarehouseForm
    title = "Edit warehouse"
    success_message = "Warehouse updated."
    success_url = reverse_lazy("inventory:warehouse_list")
    cancel_url = success_url


class WarehouseDeleteView(ProtectedDeleteView):
    permission_required = "inventory.delete_warehouse"
    model = Warehouse
    success_url = reverse_lazy("inventory:warehouse_list")


# --------------------------------------------------------------- stock views
class StockListView(SearchListView):
    permission_required = "inventory.view_stock"
    template_name = "inventory/stock_list.html"
    search_fields = ("product__name", "product__sku", "warehouse__name")
    sort_fields = {"product": "product__name", "quantity": "quantity", "warehouse": "warehouse__name"}

    def base_queryset(self):
        return stock_levels().order_by("product__name")

    def get_queryset(self):
        qs = super().get_queryset()
        warehouse = self.request.GET.get("warehouse")
        if warehouse and warehouse.isdigit():
            qs = qs.filter(warehouse_id=warehouse)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["warehouses"] = Warehouse.objects.all()
        ctx["warehouse"] = self.request.GET.get("warehouse", "")
        return ctx


class LowStockView(PermMixin, ListView):
    permission_required = "inventory.view_stock"
    template_name = "inventory/low_stock.html"
    context_object_name = "products"

    def get_queryset(self):
        return low_stock_products()


class MovementListView(SearchListView):
    permission_required = "inventory.view_stocktransaction"
    template_name = "inventory/movement_list.html"
    paginate_by = 25
    search_fields = ("product__name", "product__sku", "reference", "note")

    def base_queryset(self):
        return StockTransaction.objects.select_related("product", "warehouse", "created_by")

    def get_queryset(self):
        qs = super().get_queryset()
        g = self.request.GET
        if g.get("warehouse", "").isdigit():
            qs = qs.filter(warehouse_id=g["warehouse"])
        if g.get("type") in StockTransaction.Type.values:
            qs = qs.filter(transaction_type=g["type"])
        if g.get("product", "").isdigit():
            qs = qs.filter(product_id=g["product"])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        g = self.request.GET
        ctx.update(
            warehouses=Warehouse.objects.all(), types=StockTransaction.Type.choices,
            warehouse=g.get("warehouse", ""), type=g.get("type", ""),
        )
        return ctx


# ------------------------------------------------------------- stock actions
class StockOperationView(PermMixin, FormView):
    """Base for the four stock forms: calls an InventoryService method and
    turns business-rule errors into form errors."""

    template_name = "form.html"
    title = ""
    success_message = ""
    success_url = reverse_lazy("inventory:movement_list")

    def perform(self, data):  # pragma: no cover - abstract
        raise NotImplementedError

    def form_valid(self, form):
        try:
            self.perform(form.cleaned_data)
        except DomainError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, self.success_message)
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(title=self.title, cancel_url=reverse_lazy("inventory:stock_list"))
        return ctx


class StockInView(StockOperationView):
    permission_required = "inventory.add_stocktransaction"
    form_class = StockMovementForm
    title = "Stock in"
    success_message = "Stock added."

    def perform(self, d):
        InventoryService.stock_in(
            product=d["product"], warehouse=d["warehouse"], quantity=d["quantity"],
            user=self.request.user, reference=d["reference"], note=d["note"],
        )


class StockOutView(StockOperationView):
    permission_required = "inventory.add_stocktransaction"
    form_class = StockMovementForm
    title = "Stock out"
    success_message = "Stock removed."

    def perform(self, d):
        InventoryService.stock_out(
            product=d["product"], warehouse=d["warehouse"], quantity=d["quantity"],
            user=self.request.user, reference=d["reference"], note=d["note"],
        )


class StockAdjustView(StockOperationView):
    permission_required = "inventory.adjust_stock"
    form_class = StockAdjustmentForm
    title = "Stock adjustment"
    success_message = "Stock adjusted."

    def perform(self, d):
        InventoryService.adjust_to(
            product=d["product"], warehouse=d["warehouse"], new_quantity=d["new_quantity"],
            user=self.request.user, reason=d["reason"],
        )


class StockTransferView(StockOperationView):
    permission_required = "inventory.transfer_stock"
    form_class = StockTransferForm
    title = "Transfer stock between warehouses"
    success_message = "Stock transferred."

    def perform(self, d):
        InventoryService.transfer(
            product=d["product"], from_warehouse=d["from_warehouse"], to_warehouse=d["to_warehouse"],
            quantity=d["quantity"], user=self.request.user, note=d["note"],
        )
