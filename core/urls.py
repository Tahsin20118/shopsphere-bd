from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.ShopSettingsView.as_view(), name="shop_settings"),
]
