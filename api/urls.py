from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("categories", views.CategoryViewSet, basename="category")
router.register("products", views.ProductViewSet, basename="product")
router.register("suppliers", views.SupplierViewSet, basename="supplier")
router.register("customers", views.CustomerViewSet, basename="customer")
router.register("warehouses", views.WarehouseViewSet, basename="warehouse")
router.register("stock", views.StockViewSet, basename="stock")
router.register("stock-transactions", views.StockTransactionViewSet, basename="stocktransaction")
router.register("purchase-orders", views.PurchaseOrderViewSet, basename="purchaseorder")
router.register("sales-orders", views.SalesOrderViewSet, basename="salesorder")
router.register("warranties", views.WarrantyViewSet, basename="warranty")
router.register("service-requests", views.ServiceRequestViewSet, basename="servicerequest")

urlpatterns = [
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="api_docs"),
    path("stock/stock-in/", views.StockInAPIView.as_view(), name="api_stock_in"),
    path("stock/stock-out/", views.StockOutAPIView.as_view(), name="api_stock_out"),
    path("stock/adjust/", views.StockAdjustAPIView.as_view(), name="api_stock_adjust"),
    path("stock/transfer/", views.StockTransferAPIView.as_view(), name="api_stock_transfer"),
    path("reports/dashboard/", views.DashboardAPIView.as_view(), name="api_dashboard"),
    path("", include(router.urls)),
]
