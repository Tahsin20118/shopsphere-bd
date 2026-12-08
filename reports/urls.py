from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.DashboardView.as_view(), name="dashboard"),
    path("reports/daily-sales/", views.DailySalesView.as_view(), name="daily_sales"),
    path("reports/monthly-sales/", views.MonthlySalesView.as_view(), name="monthly_sales"),
    path("reports/purchases/", views.PurchaseReportView.as_view(), name="purchase_report"),
    path("reports/inventory/", views.InventoryReportView.as_view(), name="inventory_report"),
    path("reports/low-stock/", views.LowStockReportView.as_view(), name="low_stock_report"),
    path("reports/profit/", views.ProfitReportView.as_view(), name="profit_report"),
]
