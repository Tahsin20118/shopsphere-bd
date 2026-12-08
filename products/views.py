from django.db.models import Count
from django.urls import reverse_lazy
from django.views.generic import DetailView

from core.views import CreateRecordView, PermMixin, ProtectedDeleteView, SearchListView, UpdateRecordView
from inventory.models import Stock, StockTransaction
from inventory.selectors import products_with_total_stock

from .forms import CategoryForm, ProductForm
from .models import Category, Product


# ---------------------------------------------------------------- categories
class CategoryListView(SearchListView):
    permission_required = "products.view_category"
    model = Category
    template_name = "products/category_list.html"
    search_fields = ("name", "description")
    sort_fields = {"name": "name", "products": "product_count"}

    def base_queryset(self):
        # annotate(Count) = one query with GROUP BY instead of one COUNT per row
        return (Category.objects.select_related("parent")
                .annotate(product_count=Count("products")).order_by("name"))


class CategoryCreateView(CreateRecordView):
    permission_required = "products.add_category"
    model = Category
    form_class = CategoryForm
    title = "Add category"
    success_message = "Category created."
    success_url = reverse_lazy("products:category_list")
    cancel_url = success_url


class CategoryUpdateView(UpdateRecordView):
    permission_required = "products.change_category"
    model = Category
    form_class = CategoryForm
    title = "Edit category"
    success_message = "Category updated."
    success_url = reverse_lazy("products:category_list")
    cancel_url = success_url


class CategoryDeleteView(ProtectedDeleteView):
    permission_required = "products.delete_category"
    model = Category
    success_url = reverse_lazy("products:category_list")


# ------------------------------------------------------------------ products
class ProductListView(SearchListView):
    permission_required = "products.view_product"
    model = Product
    template_name = "products/product_list.html"
    search_fields = ("name", "sku", "barcode", "brand")
    sort_fields = {
        "name": "name", "sku": "sku", "price": "selling_price",
        "stock": "total_stock", "newest": "created_at",
    }

    def base_queryset(self):
        return products_with_total_stock().select_related("category").order_by("name")

    def get_queryset(self):
        qs = super().get_queryset()
        category_id = self.request.GET.get("category")
        if category_id and category_id.isdigit():
            category = Category.objects.filter(pk=category_id).first()
            if category:  # include products of nested sub-categories
                qs = qs.filter(category_id__in=category.descendant_ids())
        status = self.request.GET.get("status")
        if status in ("active", "inactive"):
            qs = qs.filter(is_active=(status == "active"))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["categories"] = Category.objects.all()
        ctx["category"] = self.request.GET.get("category", "")
        ctx["status"] = self.request.GET.get("status", "")
        return ctx


class ProductDetailView(PermMixin, DetailView):
    permission_required = "products.view_product"
    model = Product
    template_name = "products/product_detail.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        stock_rows = Stock.objects.filter(product=self.object).select_related("warehouse")
        ctx["stock_rows"] = stock_rows
        ctx["total_stock"] = sum(r.quantity for r in stock_rows)
        ctx["recent_movements"] = (
            StockTransaction.objects.filter(product=self.object)
            .select_related("warehouse", "created_by")[:10]
        )
        return ctx


class ProductCreateView(CreateRecordView):
    permission_required = "products.add_product"
    model = Product
    form_class = ProductForm
    title = "Add product"
    success_message = "Product created."
    success_url = reverse_lazy("products:product_list")
    cancel_url = success_url


class ProductUpdateView(UpdateRecordView):
    permission_required = "products.change_product"
    model = Product
    form_class = ProductForm
    title = "Edit product"
    success_message = "Product updated."
    cancel_url = reverse_lazy("products:product_list")

    def get_success_url(self):
        return reverse_lazy("products:product_detail", args=[self.object.pk])


class ProductDeleteView(ProtectedDeleteView):
    permission_required = "products.delete_product"
    model = Product
    success_url = reverse_lazy("products:product_list")
