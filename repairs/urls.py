from django.urls import path

from . import views

app_name = "repairs"

urlpatterns = [
    path("", views.RequestListView.as_view(), name="request_list"),
    path("new/", views.RequestCreateView.as_view(), name="request_create"),
    path("<int:pk>/", views.RequestDetailView.as_view(), name="request_detail"),
    path("<int:pk>/edit/", views.RequestUpdateView.as_view(), name="request_update"),
    path("<int:pk>/status/", views.RequestStatusView.as_view(), name="request_status"),
]
