"""Render every page as an administrator and check nothing crashes (HTTP 200)."""
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from core.dto import OrderLine
from purchases.services import PurchaseService
from repairs.services import RepairService
from sales.services import SalesService
from warranty.services import WarrantyService

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(stocked, product2, supplier, customer, warehouse, admin_user):
    po = PurchaseService.create_order(supplier=supplier, warehouse=warehouse, order_date=date(2026, 6, 1),
                                      lines=[OrderLine(product2, 5, Decimal("400"))], submit=True, user=admin_user)
    so = SalesService.create_order(warehouse=warehouse, customer=customer,
                                   lines=[OrderLine(stocked, 1, Decimal("72000"))], user=admin_user)
    done = SalesService.create_order(warehouse=warehouse, lines=[OrderLine(stocked, 1, Decimal("72000"))])
    SalesService.complete_order(done)
    w = WarrantyService.register(product=stocked, customer=customer, serial_number="SN1", purchase_date=date.today())
    sr = RepairService.create_request(customer=customer, product=stocked, problem_description="x", user=admin_user)
    return dict(po=po, so=so, done=done, w=w, sr=sr, p=stocked, wh=warehouse, sup=supplier, cust=customer)


STATIC_URLS = [
    "reports:dashboard", "reports:daily_sales", "reports:monthly_sales", "reports:purchase_report",
    "reports:inventory_report", "reports:low_stock_report", "reports:profit_report",
    "products:product_list", "products:product_create", "products:category_list", "products:category_create",
    "inventory:stock_list", "inventory:low_stock", "inventory:movement_list", "inventory:stock_in",
    "inventory:stock_out", "inventory:stock_adjust", "inventory:stock_transfer",
    "inventory:warehouse_list", "inventory:warehouse_create",
    "suppliers:supplier_list", "suppliers:supplier_create", "customers:customer_list", "customers:customer_create",
    "purchases:purchase_list", "purchases:purchase_create", "sales:sale_list", "sales:sale_create",
    "warranty:warranty_list", "warranty:warranty_create", "repairs:request_list", "repairs:request_create",
    "accounts:user_list", "accounts:user_create", "accounts:profile", "accounts:profile_edit",
    "accounts:password_change", "core:shop_settings",
]


@pytest.mark.parametrize("name", STATIC_URLS)
def test_list_and_form_pages_render(name, login, admin_user, world):
    response = login(admin_user).get(reverse(name))
    assert response.status_code == 200, name


def test_detail_and_edit_pages_render(login, admin_user, world):
    c = login(admin_user)
    pages = [
        reverse("products:product_detail", args=[world["p"].pk]), reverse("products:product_update", args=[world["p"].pk]),
        reverse("products:product_delete", args=[world["p"].pk]),
        reverse("inventory:warehouse_detail", args=[world["wh"].pk]), reverse("inventory:warehouse_update", args=[world["wh"].pk]),
        reverse("suppliers:supplier_detail", args=[world["sup"].pk]), reverse("customers:customer_detail", args=[world["cust"].pk]),
        reverse("purchases:purchase_detail", args=[world["po"].pk]), reverse("purchases:purchase_update", args=[world["po"].pk]),
        reverse("sales:sale_detail", args=[world["so"].pk]), reverse("sales:sale_update", args=[world["so"].pk]),
        reverse("sales:sale_detail", args=[world["done"].pk]), reverse("sales:invoice_detail", args=[world["done"].pk]),
        reverse("warranty:warranty_detail", args=[world["w"].pk]), reverse("warranty:warranty_update", args=[world["w"].pk]),
        reverse("repairs:request_detail", args=[world["sr"].pk]), reverse("repairs:request_update", args=[world["sr"].pk]),
        reverse("accounts:user_update", args=[admin_user.pk]),
    ]
    for url in pages:
        assert c.get(url).status_code == 200, url


@pytest.mark.parametrize("name", [
    "reports:daily_sales", "reports:monthly_sales", "reports:purchase_report", "reports:inventory_report",
    "reports:low_stock_report", "reports:profit_report",
])
def test_csv_exports(name, login, admin_user, world):
    response = login(admin_user).get(reverse(name) + "?export=csv")
    assert response.status_code == 200 and response["Content-Type"].startswith("text/csv")
    assert response.content.startswith("\ufeff".encode())


def test_search_sort_and_pagination_do_not_crash(login, admin_user, world):
    c = login(admin_user)
    for url in ["?q=dell&sort=-price&page=1", "?sort=stock", "?status=active&category=999", "?page=abc"]:
        assert c.get(reverse("products:product_list") + url).status_code in (200, 404)
    assert c.get(reverse("reports:monthly_sales") + "?year=abc&month=99").status_code == 200
    assert c.get(reverse("reports:profit_report") + "?start=2026-12-31&end=2026-01-01").status_code == 200
