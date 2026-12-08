from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    path("", views.StockListView.as_view(), name="stock_list"),
    path("low-stock/", views.LowStockView.as_view(), name="low_stock"),
    path("movements/", views.MovementListView.as_view(), name="movement_list"),
    path("stock-in/", views.StockInView.as_view(), name="stock_in"),
    path("stock-out/", views.StockOutView.as_view(), name="stock_out"),
    path("adjust/", views.StockAdjustView.as_view(), name="stock_adjust"),
    path("transfer/", views.StockTransferView.as_view(), name="stock_transfer"),
    path("warehouses/", views.WarehouseListView.as_view(), name="warehouse_list"),
    path("warehouses/add/", views.WarehouseCreateView.as_view(), name="warehouse_create"),
    path("warehouses/<int:pk>/", views.WarehouseDetailView.as_view(), name="warehouse_detail"),
    path("warehouses/<int:pk>/edit/", views.WarehouseUpdateView.as_view(), name="warehouse_update"),
    path("warehouses/<int:pk>/delete/", views.WarehouseDeleteView.as_view(), name="warehouse_delete"),
]
