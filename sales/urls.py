from django.urls import path

from . import views

app_name = "sales"

urlpatterns = [
    path("", views.SaleListView.as_view(), name="sale_list"),
    path("new/", views.SaleCreateView.as_view(), name="sale_create"),
    path("<int:pk>/", views.SaleDetailView.as_view(), name="sale_detail"),
    path("<int:pk>/edit/", views.SaleUpdateView.as_view(), name="sale_update"),
    path("<int:pk>/complete/", views.SaleCompleteView.as_view(), name="sale_complete"),
    path("<int:pk>/cancel/", views.SaleCancelView.as_view(), name="sale_cancel"),
    path("<int:pk>/invoice/", views.InvoiceView.as_view(), name="invoice_detail"),
]
