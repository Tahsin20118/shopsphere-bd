from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.generics import GenericAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from customers.selectors import customers_with_totals
from inventory.models import Stock, StockTransaction, Warehouse
from inventory.selectors import products_with_total_stock
from inventory.services import InventoryService
from products.models import Category
from purchases.models import PurchaseOrder
from purchases.services import PurchaseService
from repairs.models import ServiceRequest
from repairs.services import RepairService
from reports.services import ReportService
from sales.models import SalesOrder
from sales.services import SalesService
from suppliers.models import Supplier
from warranty.models import Warranty
from warranty.services import WarrantyService

from . import serializers as s
from .permissions import require_perm


class PerActionPermissionMixin:
    """Map custom @action names to a specific permission."""

    action_permissions = {}

    def get_permissions(self):
        codename = self.action_permissions.get(getattr(self, "action", None))
        if codename:
            return [IsAuthenticated(), require_perm(codename)()]
        return super().get_permissions()


# --------------------------------------------------------------- catalogue
class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.all().order_by("name")
    serializer_class = s.CategorySerializer
    filterset_fields = ["parent"]
    search_fields = ["name"]


class ProductViewSet(viewsets.ModelViewSet):
    queryset = products_with_total_stock().select_related("category").order_by("name")
    serializer_class = s.ProductSerializer
    filterset_fields = ["category", "is_active", "brand"]
    search_fields = ["name", "sku", "barcode", "brand"]
    ordering_fields = ["name", "sku", "selling_price", "total_stock", "created_at"]


class SupplierViewSet(viewsets.ModelViewSet):
    queryset = Supplier.objects.all().order_by("company_name")
    serializer_class = s.SupplierSerializer
    filterset_fields = ["is_active", "city"]
    search_fields = ["company_name", "contact_person", "phone", "email"]


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = customers_with_totals().order_by("name")
    serializer_class = s.CustomerSerializer
    search_fields = ["name", "phone", "email"]
    ordering_fields = ["name", "total_purchases", "order_count"]


class WarehouseViewSet(viewsets.ModelViewSet):
    queryset = Warehouse.objects.all().order_by("name")
    serializer_class = s.WarehouseSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "code", "city"]


# --------------------------------------------------------------- inventory
class StockViewSet(viewsets.ReadOnlyModelViewSet):
    """Current stock levels. Quantities change only through the movement endpoints."""

    queryset = Stock.objects.select_related("product", "warehouse").order_by("product__name")
    serializer_class = s.StockSerializer
    filterset_fields = ["product", "warehouse"]
    search_fields = ["product__name", "product__sku"]


class StockTransactionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StockTransaction.objects.all()
    serializer_class = s.StockTransactionSerializer
    filterset_fields = ["product", "warehouse", "transaction_type", "reference"]
    ordering_fields = ["created_at"]


class StockActionView(GenericAPIView):
    """Base for POST-only stock operations (no model => explicit permission)."""

    required_permission = None
    queryset = StockTransaction.objects.none()

    def get_permissions(self):
        return [IsAuthenticated(), require_perm(self.required_permission)()]

    def respond(self, *transactions):
        return Response(s.StockTransactionSerializer(transactions, many=True).data, status=status.HTTP_201_CREATED)


class StockInAPIView(StockActionView):
    serializer_class = s.StockMovementInput
    required_permission = "inventory.add_stocktransaction"

    def post(self, request):
        d = self.get_serializer(data=request.data)
        d.is_valid(raise_exception=True)
        v = d.validated_data
        return self.respond(InventoryService.stock_in(
            product=v["product"], warehouse=v["warehouse"], quantity=v["quantity"],
            user=request.user, reference=v["reference"], note=v["note"]))


class StockOutAPIView(StockActionView):
    serializer_class = s.StockMovementInput
    required_permission = "inventory.add_stocktransaction"

    def post(self, request):
        d = self.get_serializer(data=request.data)
        d.is_valid(raise_exception=True)
        v = d.validated_data
        return self.respond(InventoryService.stock_out(
            product=v["product"], warehouse=v["warehouse"], quantity=v["quantity"],
            user=request.user, reference=v["reference"], note=v["note"]))


class StockAdjustAPIView(StockActionView):
    serializer_class = s.StockAdjustInput
    required_permission = "inventory.adjust_stock"

    def post(self, request):
        d = self.get_serializer(data=request.data)
        d.is_valid(raise_exception=True)
        v = d.validated_data
        return self.respond(InventoryService.adjust_to(
            product=v["product"], warehouse=v["warehouse"], new_quantity=v["new_quantity"],
            user=request.user, reason=v["reason"]))


class StockTransferAPIView(StockActionView):
    serializer_class = s.StockTransferInput
    required_permission = "inventory.transfer_stock"

    def post(self, request):
        d = self.get_serializer(data=request.data)
        d.is_valid(raise_exception=True)
        v = d.validated_data
        return self.respond(*InventoryService.transfer(
            product=v["product"], from_warehouse=v["from_warehouse"], to_warehouse=v["to_warehouse"],
            quantity=v["quantity"], user=request.user, note=v["note"]))


# ------------------------------------------------------------------ orders
class OrderViewSet(PerActionPermissionMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                   mixins.UpdateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """No DELETE (orders are cancelled, never erased) and no PATCH (nested lines are replaced as a whole)."""

    http_method_names = ["get", "post", "put", "head", "options"]
    read_serializer = None
    write_serializer = None

    def get_serializer_class(self):
        if self.action in ("create", "update"):
            return self.write_serializer
        return self.read_serializer


class PurchaseOrderViewSet(OrderViewSet):
    queryset = PurchaseOrder.objects.select_related("supplier").prefetch_related("items__product").order_by("-order_date", "-id")
    read_serializer = s.PurchaseOrderSerializer
    write_serializer = s.PurchaseOrderWriteSerializer
    filterset_fields = ["status", "supplier", "warehouse"]
    search_fields = ["number", "supplier__company_name"]
    action_permissions = {
        "submit": "purchases.change_purchaseorder",
        "receive": "purchases.receive_purchaseorder",
        "cancel": "purchases.change_purchaseorder",
    }

    @extend_schema(request=None, responses=s.PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        return Response(self.read_serializer(PurchaseService.submit(self.get_object())).data)

    @extend_schema(request=None, responses=s.PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def receive(self, request, pk=None):
        order = PurchaseService.receive(self.get_object(), user=request.user)
        return Response(self.read_serializer(order).data)

    @extend_schema(request=None, responses=s.PurchaseOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return Response(self.read_serializer(PurchaseService.cancel(self.get_object())).data)


class SalesOrderViewSet(OrderViewSet):
    queryset = SalesOrder.objects.select_related("customer", "invoice").prefetch_related(
        "items__product", "payments").order_by("-created_at", "-id")
    read_serializer = s.SalesOrderSerializer
    write_serializer = s.SalesOrderWriteSerializer
    filterset_fields = ["status", "customer", "warehouse", "payment_method"]
    search_fields = ["number", "customer__name", "customer__phone"]
    action_permissions = {"complete": "sales.complete_salesorder", "cancel": "sales.change_salesorder"}

    @extend_schema(request=s.CompleteSaleInput, responses=s.SalesOrderSerializer)
    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        data = s.CompleteSaleInput(data=request.data)
        data.is_valid(raise_exception=True)
        order = SalesService.complete_order(
            self.get_object(), user=request.user, payment_method=data.validated_data.get("payment_method"),
            reference=data.validated_data["reference"], provider=data.validated_data["provider"])
        return Response(self.read_serializer(SalesOrder.objects.get(pk=order.pk)).data)

    @extend_schema(request=None, responses=s.SalesOrderSerializer)
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        order = SalesService.cancel_order(self.get_object(), user=request.user)
        return Response(self.read_serializer(order).data)


# ----------------------------------------------------- warranty and repairs
class WarrantyViewSet(viewsets.ModelViewSet):
    queryset = Warranty.objects.select_related("product", "customer").order_by("expires_on")
    serializer_class = s.WarrantySerializer
    filterset_fields = ["product", "customer", "is_void"]
    search_fields = ["serial_number", "product__name", "customer__name"]

    @extend_schema(responses=s.WarrantySerializer(many=True))
    @action(detail=False, methods=["get"], url_path="expiring-soon")
    def expiring_soon(self, request):
        return Response(s.WarrantySerializer(WarrantyService.expiring_soon(), many=True).data)


class ServiceRequestViewSet(PerActionPermissionMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin,
                            mixins.UpdateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = ServiceRequest.objects.select_related("customer", "product").prefetch_related("logs").order_by("-created_at")
    serializer_class = s.ServiceRequestSerializer
    filterset_fields = ["status", "customer", "technician"]
    search_fields = ["number", "serial_number", "customer__name", "device_name"]
    action_permissions = {"change_status": "repairs.change_servicerequest"}

    @extend_schema(request=s.ServiceStatusInput, responses=s.ServiceRequestSerializer)
    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        data = s.ServiceStatusInput(data=request.data)
        data.is_valid(raise_exception=True)
        v = data.validated_data
        updated = RepairService.change_status(self.get_object(), v["status"], user=request.user,
                                              note=v["note"], final_cost=v.get("final_cost"))
        return Response(self.get_serializer(updated).data)


# ----------------------------------------------------------------- reports
class DashboardAPIView(APIView):
    """Headline numbers and chart series (same data as the dashboard page)."""

    def get_permissions(self):
        return [IsAuthenticated(), require_perm("reports.view_dashboard")()]

    @extend_schema(responses=dict)
    def get(self, request):
        data = ReportService.dashboard()
        return Response({
            "stats": data["stats"],
            "low_stock_count": data["low_stock_count"],
            "low_stock": [{"id": p.pk, "sku": p.sku, "name": p.name, "total_stock": p.total_stock,
                           "min_stock_level": p.min_stock_level} for p in data["low_stock"]],
            "charts": data["charts"],
        })
