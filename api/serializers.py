from rest_framework import serializers

from core.dto import OrderLine
from customers.models import Customer
from inventory.models import Stock, StockTransaction, Warehouse
from products.models import Category, Product
from purchases.models import PurchaseItem, PurchaseOrder
from purchases.services import PurchaseService
from repairs.models import ServiceLog, ServiceRequest
from repairs.services import RepairService
from sales.models import Payment, SalesItem, SalesOrder
from sales.payments import MFS_PROVIDERS
from sales.services import SalesService
from suppliers.models import Supplier
from warranty.models import Warranty


# --------------------------------------------------------------- catalogue
class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "parent", "description"]

    def validate_parent(self, parent):
        instance = self.instance
        if instance and parent and (parent.pk == instance.pk or parent.pk in instance.descendant_ids()):
            raise serializers.ValidationError("A category cannot be moved under itself or its sub-categories.")
        return parent


class ProductSerializer(serializers.ModelSerializer):
    total_stock = serializers.IntegerField(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = ["id", "name", "sku", "barcode", "category", "category_name", "brand", "description",
                  "purchase_price", "selling_price", "min_stock_level", "is_active", "image", "total_stock"]
        read_only_fields = ["image"]  # images are uploaded through the web UI

    def validate_sku(self, value):
        value = value.strip().upper()
        clash = Product.objects.filter(sku=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise serializers.ValidationError("A product with this SKU already exists.")
        return value

    def validate_barcode(self, value):
        return (value or "").strip() or None


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "company_name", "contact_person", "email", "phone", "address", "city", "business_id", "is_active"]


class CustomerSerializer(serializers.ModelSerializer):
    order_count = serializers.IntegerField(read_only=True)
    total_purchases = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "email", "address", "order_count", "total_purchases"]


class WarehouseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Warehouse
        fields = ["id", "name", "code", "address", "city", "is_active"]


# --------------------------------------------------------------- inventory
class StockSerializer(serializers.ModelSerializer):
    sku = serializers.CharField(source="product.sku", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    warehouse_name = serializers.CharField(source="warehouse.name", read_only=True)

    class Meta:
        model = Stock
        fields = ["id", "product", "sku", "product_name", "warehouse", "warehouse_name", "quantity"]


class StockTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockTransaction
        fields = ["id", "product", "warehouse", "transaction_type", "quantity_change", "quantity_after",
                  "reference", "transfer_group", "note", "created_by", "created_at"]


class StockMovementInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_active=True))
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=40, default="")
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


class StockAdjustInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_active=True))
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    new_quantity = serializers.IntegerField(min_value=0)
    reason = serializers.CharField(max_length=255)


class StockTransferInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_active=True))
    from_warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    to_warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")


# ------------------------------------------------------------------ orders
class OrderLineInput(serializers.Serializer):
    product = serializers.PrimaryKeyRelatedField(queryset=Product.objects.filter(is_active=True))
    quantity = serializers.IntegerField(min_value=1)
    unit_price = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)


def to_lines(items):
    return [OrderLine(i["product"], i["quantity"], i["unit_price"]) for i in items]


class PurchaseItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    line_total = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = PurchaseItem
        fields = ["id", "product", "product_name", "quantity", "unit_cost", "line_total"]


class PurchaseOrderSerializer(serializers.ModelSerializer):
    items = PurchaseItemSerializer(many=True, read_only=True)
    supplier_name = serializers.CharField(source="supplier.company_name", read_only=True)

    class Meta:
        model = PurchaseOrder
        fields = ["id", "number", "supplier", "supplier_name", "warehouse", "status", "order_date",
                  "expected_date", "shipping_cost", "subtotal", "total", "notes", "received_at", "items"]


class PurchaseOrderWriteSerializer(serializers.Serializer):
    supplier = serializers.PrimaryKeyRelatedField(queryset=Supplier.objects.filter(is_active=True))
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    order_date = serializers.DateField()
    expected_date = serializers.DateField(required=False, allow_null=True)
    shipping_cost = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, default=0)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    submit = serializers.BooleanField(required=False, default=False, write_only=True)
    items = OrderLineInput(many=True, allow_empty=False)

    def create(self, data):
        return PurchaseService.create_order(
            supplier=data["supplier"], warehouse=data["warehouse"], lines=to_lines(data["items"]),
            order_date=data["order_date"], expected_date=data.get("expected_date"),
            shipping_cost=data["shipping_cost"], notes=data["notes"], submit=data["submit"],
            user=self.context["request"].user,
        )

    def update(self, instance, data):
        return PurchaseService.update_order(
            instance, supplier=data["supplier"], warehouse=data["warehouse"], lines=to_lines(data["items"]),
            order_date=data["order_date"], expected_date=data.get("expected_date"),
            shipping_cost=data["shipping_cost"], notes=data["notes"],
        )

    def to_representation(self, instance):
        return PurchaseOrderSerializer(instance, context=self.context).data


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "method", "amount", "status", "reference", "provider", "paid_at"]


class SalesItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    line_total = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)

    class Meta:
        model = SalesItem
        fields = ["id", "product", "product_name", "quantity", "unit_price", "line_total"]


class SalesOrderSerializer(serializers.ModelSerializer):
    items = SalesItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    invoice_number = serializers.SerializerMethodField()

    class Meta:
        model = SalesOrder
        fields = ["id", "number", "customer", "warehouse", "status", "payment_method", "subtotal",
                  "discount_amount", "total_amount", "notes", "completed_at", "cancelled_at",
                  "invoice_number", "items", "payments"]

    def get_invoice_number(self, obj) -> str | None:
        invoice = getattr(obj, "invoice", None)
        return invoice.invoice_number if invoice else None


class SalesOrderWriteSerializer(serializers.Serializer):
    customer = serializers.PrimaryKeyRelatedField(queryset=Customer.objects.all(), required=False, allow_null=True)
    warehouse = serializers.PrimaryKeyRelatedField(queryset=Warehouse.objects.filter(is_active=True))
    payment_method = serializers.ChoiceField(choices=SalesOrder.PaymentMethod.choices, default="cash")
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, default=0)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    items = OrderLineInput(many=True, allow_empty=False)

    def create(self, data):
        return SalesService.create_order(
            warehouse=data["warehouse"], lines=to_lines(data["items"]), user=self.context["request"].user,
            customer=data.get("customer"), discount=data["discount_amount"],
            payment_method=data["payment_method"], notes=data["notes"],
        )

    def update(self, instance, data):
        return SalesService.update_order(
            instance, warehouse=data["warehouse"], lines=to_lines(data["items"]), customer=data.get("customer"),
            discount=data["discount_amount"], payment_method=data["payment_method"], notes=data["notes"],
        )

    def to_representation(self, instance):
        return SalesOrderSerializer(instance, context=self.context).data


class CompleteSaleInput(serializers.Serializer):
    payment_method = serializers.ChoiceField(choices=SalesOrder.PaymentMethod.choices, required=False)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=60, default="")
    provider = serializers.ChoiceField(choices=[(p, p) for p in MFS_PROVIDERS], required=False, allow_blank=True, default="")


# ---------------------------------------------------------------- warranty
class WarrantySerializer(serializers.ModelSerializer):
    status = serializers.CharField(read_only=True)
    expires_on = serializers.DateField(read_only=True)

    class Meta:
        model = Warranty
        fields = ["id", "product", "customer", "sales_order", "serial_number", "purchase_date",
                  "duration_months", "expires_on", "is_void", "status", "notes"]

    def validate_serial_number(self, value):
        value = value.strip().upper()
        product = self.initial_data.get("product")
        clash = Warranty.objects.filter(product_id=product, serial_number=value)
        if self.instance:
            clash = clash.exclude(pk=self.instance.pk)
        if product and clash.exists():
            raise serializers.ValidationError("This serial number is already registered for the product.")
        return value


# ----------------------------------------------------------------- repairs
class ServiceLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceLog
        fields = ["from_status", "to_status", "note", "changed_by", "created_at"]


class ServiceRequestSerializer(serializers.ModelSerializer):
    logs = ServiceLogSerializer(many=True, read_only=True)

    class Meta:
        model = ServiceRequest
        fields = ["id", "number", "customer", "product", "device_name", "serial_number", "problem_description",
                  "technician", "status", "estimated_cost", "final_cost", "notes", "completed_at",
                  "delivered_at", "created_at", "logs"]
        read_only_fields = ["status", "final_cost", "completed_at", "delivered_at"]

    def create(self, data):
        return RepairService.create_request(user=self.context["request"].user, **data)


class ServiceStatusInput(serializers.Serializer):
    status = serializers.ChoiceField(choices=ServiceRequest.Status.choices)
    note = serializers.CharField(required=False, allow_blank=True, max_length=255, default="")
    final_cost = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True)
