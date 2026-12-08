from django.urls import path

from . import views

app_name = "warranty"

urlpatterns = [
    path("", views.WarrantyListView.as_view(), name="warranty_list"),
    path("add/", views.WarrantyCreateView.as_view(), name="warranty_create"),
    path("<int:pk>/", views.WarrantyDetailView.as_view(), name="warranty_detail"),
    path("<int:pk>/edit/", views.WarrantyUpdateView.as_view(), name="warranty_update"),
]
