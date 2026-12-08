from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from accounts.models import User
from inventory.models import StockTransaction
from inventory.services import InventoryService
from products.models import Category, Product
from purchases.models import PurchaseOrder
from sales.models import SalesOrder

pytestmark = pytest.mark.django_db


def formset_data(rows, prefix="lines"):
    data = {f"{prefix}-TOTAL_FORMS": str(len(rows)), f"{prefix}-INITIAL_FORMS": "0",
            f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"}
    for i, (product, qty, price) in enumerate(rows):
        data.update({f"{prefix}-{i}-product": str(product.pk), f"{prefix}-{i}-quantity": str(qty),
                     f"{prefix}-{i}-unit_price": str(price)})
    return data


def qty(p, w):
    return InventoryService.available(p, w)


# ------------------------------------------------------------ auth + access
def test_anonymous_is_redirected_to_login(client):
    for name in ["reports:dashboard", "products:product_list", "sales:sale_list", "accounts:user_list"]:
        r = client.get(reverse(name))
        assert r.status_code == 302 and "/accounts/login/" in r["Location"]


def test_login_logout_and_bad_password(client, admin_user):
    assert client.post(reverse("accounts:login"), {"username": "admin1", "password": "wrong"}).status_code == 200
    r = client.post(reverse("accounts:login"), {"username": "admin1", "password": "pass12345!X"})
    assert r.status_code == 302 and r["Location"] == reverse("reports:dashboard")
    assert client.get(reverse("reports:dashboard")).status_code == 200
    assert client.post(reverse("accounts:logout")).status_code == 302
    assert client.get(reverse("reports:dashboard")).status_code == 302


def test_logout_requires_post(login, admin_user):
    assert login(admin_user).get(reverse("accounts:logout")).status_code == 405


def test_password_change(login, admin_user):
    c = login(admin_user)
    r = c.post(reverse("accounts:password_change"), {
        "old_password": "pass12345!X", "new_password1": "Another-Str0ng-pw", "new_password2": "Another-Str0ng-pw"})
    assert r.status_code == 302
    admin_user.refresh_from_db()
    assert admin_user.check_password("Another-Str0ng-pw")


def test_role_permission_matrix(login, sales_user, inventory_user, manager_user, admin_user, product):
    cases = [  # (user, url name, args, expected status)
        (sales_user, "products:product_create", 403), (inventory_user, "products:product_create", 200),
        (sales_user, "accounts:user_list", 403), (manager_user, "accounts:user_list", 200),
        (manager_user, "accounts:user_create", 403), (admin_user, "accounts:user_create", 200),
        (sales_user, "reports:profit_report", 403), (inventory_user, "reports:profit_report", 403),
        (manager_user, "reports:profit_report", 200), (inventory_user, "reports:inventory_report", 200),
        (sales_user, "reports:inventory_report", 403), (sales_user, "reports:dashboard", 200),
        (sales_user, "inventory:stock_in", 403), (inventory_user, "inventory:stock_in", 200),
        (sales_user, "inventory:stock_adjust", 403), (inventory_user, "inventory:stock_adjust", 200),
        (sales_user, "purchases:purchase_list", 403), (inventory_user, "purchases:purchase_list", 200),
        (inventory_user, "sales:sale_list", 403), (sales_user, "sales:sale_create", 200),
        (manager_user, "core:shop_settings", 403), (admin_user, "core:shop_settings", 200),
        (sales_user, "suppliers:supplier_list", 403), (inventory_user, "suppliers:supplier_list", 200),
        (inventory_user, "suppliers:supplier_create", 403), (sales_user, "inventory:warehouse_create", 403),
    ]
    for user, name, expected in cases:
        assert login(user).get(reverse(name)).status_code == expected, (user.role, name)
    # delete requires delete permission
    assert login(inventory_user).post(reverse("products:product_delete", args=[product.pk])).status_code == 403
    assert Product.objects.filter(pk=product.pk).exists()


def test_sidebar_hides_links_user_cannot_use(login, sales_user):
    html = login(sales_user).get(reverse("reports:dashboard")).content.decode()
    assert 'href="/purchases/"' not in html and 'href="/accounts/users/"' not in html
    assert 'href="/products/"' in html and 'href="/sales/"' in html


def test_admin_creates_user_and_role_group_is_assigned(login, admin_user):
    r = login(admin_user).post(reverse("accounts:user_create"), {
        "username": "newbie", "first_name": "N", "last_name": "B", "email": "n@x.com", "phone": "017",
        "role": "inventory", "password1": "Sup3r-Secret-pw!", "password2": "Sup3r-Secret-pw!"})
    assert r.status_code == 302
    user = User.objects.get(username="newbie")
    assert [g.name for g in user.groups.all()] == ["Inventory Staff"]
    assert user.has_perm("inventory.adjust_stock") and not user.has_perm("sales.add_salesorder")


def test_admin_cannot_demote_or_deactivate_self(login, admin_user):
    c = login(admin_user)
    c.post(reverse("accounts:user_update", args=[admin_user.pk]),
           {"first_name": "A", "last_name": "B", "email": "", "phone": "", "role": "sales"})
    admin_user.refresh_from_db()
    assert admin_user.role == "admin" and admin_user.is_active


# ----------------------------------------------------------------- products
def test_product_crud_and_validation(login, manager_user, category):
    c = login(manager_user)
    data = {"name": "Mouse", "sku": "ms-01", "barcode": "", "category": category.pk, "brand": "X",
            "description": "", "purchase_price": "100", "selling_price": "150", "min_stock_level": 2, "is_active": "on"}
    assert c.post(reverse("products:product_create"), data).status_code == 302
    p = Product.objects.get(sku="MS-01")
    assert p.barcode is None
    # second product with blank barcode is fine, duplicate SKU (any case) is not
    assert c.post(reverse("products:product_create"), {**data, "sku": "MS-02"}).status_code == 302
    r = c.post(reverse("products:product_create"), {**data, "sku": "Ms-01"})
    assert r.status_code == 200 and b"already exists" in r.content
    assert c.post(reverse("products:product_create"), {**data, "sku": "BAD", "selling_price": "-5"}).status_code == 200
    assert Product.objects.filter(sku="BAD").count() == 0
    assert c.post(reverse("products:product_update", args=[p.pk]), {**data, "name": "Mouse v2"}).status_code == 302
    p.refresh_from_db()
    assert p.name == "Mouse v2"
    assert c.post(reverse("products:product_delete", args=[p.pk])).status_code == 302
    assert not Product.objects.filter(pk=p.pk).exists()


def test_product_with_history_cannot_be_deleted(login, manager_user, stocked):
    r = login(manager_user).post(reverse("products:product_delete", args=[stocked.pk]), follow=True)
    assert Product.objects.filter(pk=stocked.pk).exists()
    assert "cannot be deleted" in r.content.decode()


def test_image_upload_validation(login, manager_user, category, tmp_path, settings):
    from django.core.files.uploadedfile import SimpleUploadedFile
    settings.MEDIA_ROOT = tmp_path
    c = login(manager_user)
    base = {"name": "Cam", "sku": "CAM1", "category": category.pk, "purchase_price": "1", "selling_price": "2",
            "min_stock_level": 1}
    bad = SimpleUploadedFile("evil.php", b"<?php ?>", content_type="image/jpeg")
    assert c.post(reverse("products:product_create"), {**base, "image": bad}).status_code == 200
    assert not Product.objects.filter(sku="CAM1").exists()
    fake = SimpleUploadedFile("x.png", b"not really a png", content_type="image/png")
    assert c.post(reverse("products:product_create"), {**base, "image": fake}).status_code == 200


def test_category_rules(login, manager_user):
    c = login(manager_user)
    a = Category.objects.create(name="A")
    b = Category.objects.create(name="B", parent=a)
    d = Category.objects.create(name="C", parent=b)
    # moving A under its grandchild would create a cycle
    r = c.post(reverse("products:category_update", args=[a.pk]), {"name": "A", "parent": d.pk, "description": ""})
    assert r.status_code == 200
    a.refresh_from_db()
    assert a.parent is None
    # duplicate root name
    assert c.post(reverse("products:category_create"), {"name": "A", "parent": "", "description": ""}).status_code == 200
    # parent chosen in the dropdown excludes the category and its descendants
    form_html = c.get(reverse("products:category_update", args=[a.pk])).content.decode()
    assert f'value="{d.pk}"' not in form_html
    with pytest.raises(ValidationError):
        a.parent = d
        a.save()


def test_category_filter_includes_subcategories(login, manager_user, category):
    sub = Category.objects.create(name="Gaming Laptops", parent=category)
    Product.objects.create(name="ROG", sku="ROG1", category=sub, selling_price=1)
    Product.objects.create(name="Mouse", sku="M1", category=Category.objects.create(name="Mice"), selling_price=1)
    r = login(manager_user).get(reverse("products:product_list") + f"?category={category.pk}")
    assert [p.sku for p in r.context["object_list"]] == ["ROG1"]


def test_product_list_pagination_and_search(login, manager_user, category):
    Product.objects.bulk_create([Product(name=f"Item {i:02d}", sku=f"S{i:02d}", category=category, selling_price=1) for i in range(40)])
    c = login(manager_user)
    r = c.get(reverse("products:product_list"))
    assert len(r.context["object_list"]) == 15 and r.context["paginator"].num_pages == 3
    assert len(c.get(reverse("products:product_list") + "?q=item 39").context["object_list"]) == 1
    last = c.get(reverse("products:product_list") + "?page=3")
    assert len(last.context["object_list"]) == 10
    # stable order: no product appears on two pages
    seen = [p.pk for n in (1, 2, 3) for p in c.get(reverse("products:product_list") + f"?page={n}").context["object_list"]]
    assert len(seen) == len(set(seen)) == 40


# --------------------------------------------- purchase -> sale -> cancel flow
def test_full_business_flow_through_the_web_ui(login, manager_user, supplier, warehouse, stocked, customer):
    c = login(manager_user)
    # create + submit a PO for 10 more units
    data = {"supplier": supplier.pk, "warehouse": warehouse.pk, "order_date": "2026-06-01", "expected_date": "",
            "shipping_cost": "0", "notes": "", "action": "submit", **formset_data([(stocked, 10, 61000)])}
    r = c.post(reverse("purchases:purchase_create"), data)
    po = PurchaseOrder.objects.get()
    assert r.status_code == 302 and po.status == "pending" and po.total == Decimal("610000.00")
    assert qty(stocked, warehouse) == 20
    # receiving needs POST; GET is not allowed
    assert c.get(reverse("purchases:purchase_receive", args=[po.pk])).status_code == 405
    c.post(reverse("purchases:purchase_receive", args=[po.pk]))
    assert qty(stocked, warehouse) == 30
    c.post(reverse("purchases:purchase_receive", args=[po.pk]))  # double click
    assert qty(stocked, warehouse) == 30
    # create + complete a sale of 5
    sale_data = {"customer": customer.pk, "warehouse": warehouse.pk, "payment_method": "mfs",
                 "discount_amount": "1000", "notes": "", **formset_data([(stocked, 5, 72000)])}
    c.post(reverse("sales:sale_create"), sale_data)
    so = SalesOrder.objects.get()
    assert so.total_amount == Decimal("359000.00") and qty(stocked, warehouse) == 30
    c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "mfs", "provider": "", "reference": ""})
    so.refresh_from_db()
    assert so.status == "pending" and qty(stocked, warehouse) == 30
    c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "mfs", "provider": "bKash", "reference": "9A8B7C6D"})
    so.refresh_from_db()
    assert so.status == "completed" and qty(stocked, warehouse) == 25
    assert c.get(reverse("sales:invoice_detail", args=[so.pk])).status_code == 200
    c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "cash"})
    assert qty(stocked, warehouse) == 25
    # cancel completed sale restores stock exactly once
    c.post(reverse("sales:sale_cancel", args=[so.pk]))
    c.post(reverse("sales:sale_cancel", args=[so.pk]))
    assert qty(stocked, warehouse) == 30
    # ledger tells the whole story
    kinds = list(StockTransaction.objects.order_by("id").values_list("transaction_type", "quantity_after"))
    assert kinds == [("stock_in", 20), ("purchase", 30), ("sale", 25), ("sale_cancel", 30)]


def test_sale_with_too_little_stock_shows_error_and_keeps_stock(login, manager_user, warehouse, stocked):
    c = login(manager_user)
    c.post(reverse("sales:sale_create"), {"customer": "", "warehouse": warehouse.pk, "payment_method": "cash",
           "discount_amount": "0", "notes": "", **formset_data([(stocked, 100, 72000)])})
    so = SalesOrder.objects.get()
    r = c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "cash"}, follow=True)
    assert "Insufficient stock" in r.content.decode()
    assert qty(stocked, warehouse) == 20


def test_sale_form_validation_errors(login, manager_user, warehouse, stocked):
    c = login(manager_user)
    base = {"customer": "", "warehouse": warehouse.pk, "payment_method": "cash", "discount_amount": "0", "notes": ""}
    # no lines
    assert c.post(reverse("sales:sale_create"), {**base, **formset_data([])}).status_code == 200
    # duplicate product
    r = c.post(reverse("sales:sale_create"), {**base, **formset_data([(stocked, 1, 5), (stocked, 2, 5)])})
    assert r.status_code == 200 and b"more than once" in r.content
    # discount greater than subtotal
    r = c.post(reverse("sales:sale_create"), {**base, "discount_amount": "999", **formset_data([(stocked, 1, 5)])})
    assert r.status_code == 200 and b"Discount cannot exceed" in r.content
    # negative quantity
    assert c.post(reverse("sales:sale_create"), {**base, **formset_data([(stocked, -1, 5)])}).status_code == 200
    assert SalesOrder.objects.count() == 0


def test_sales_staff_cannot_cancel_completed_sale_via_web(login, sales_user, manager_user, warehouse, stocked):
    c = login(sales_user)
    c.post(reverse("sales:sale_create"), {"customer": "", "warehouse": warehouse.pk, "payment_method": "cash",
           "discount_amount": "0", "notes": "", **formset_data([(stocked, 5, 1)])})
    so = SalesOrder.objects.get()
    c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "cash"})
    assert c.post(reverse("sales:sale_cancel", args=[so.pk])).status_code == 403
    assert qty(stocked, warehouse) == 15


def test_editing_pending_sale_and_blocking_edit_after_completion(login, manager_user, warehouse, stocked, product2):
    c = login(manager_user)
    InventoryService.stock_in(product=product2, warehouse=warehouse, quantity=10)
    base = {"customer": "", "warehouse": warehouse.pk, "payment_method": "cash", "discount_amount": "0", "notes": ""}
    c.post(reverse("sales:sale_create"), {**base, **formset_data([(stocked, 1, 100)])})
    so = SalesOrder.objects.get()
    data = {**base, "discount_amount": "10", **formset_data([(product2, 2, 100)])}
    data["lines-INITIAL_FORMS"] = "0"
    assert c.post(reverse("sales:sale_update", args=[so.pk]), data).status_code == 302
    so.refresh_from_db()
    assert so.total_amount == Decimal("190.00") and so.items.get().product == product2
    c.post(reverse("sales:sale_complete", args=[so.pk]), {"payment_method": "cash"})
    r = c.get(reverse("sales:sale_update", args=[so.pk]), follow=True)
    assert "can no longer be edited" in r.content.decode()


# ------------------------------------------------------------- stock forms
def test_stock_forms(login, inventory_user, product, warehouse, warehouse2):
    c = login(inventory_user)
    assert c.post(reverse("inventory:stock_in"), {"product": product.pk, "warehouse": warehouse.pk, "quantity": 12,
                  "reference": "CH-1", "note": ""}).status_code == 302
    assert qty(product, warehouse) == 12
    r = c.post(reverse("inventory:stock_out"), {"product": product.pk, "warehouse": warehouse.pk, "quantity": 50})
    assert r.status_code == 200 and b"Insufficient stock" in r.content and qty(product, warehouse) == 12
    assert c.post(reverse("inventory:stock_out"), {"product": product.pk, "warehouse": warehouse.pk, "quantity": 0}).status_code == 200
    assert c.post(reverse("inventory:stock_adjust"), {"product": product.pk, "warehouse": warehouse.pk,
                  "new_quantity": 10, "reason": "recount"}).status_code == 302
    assert c.post(reverse("inventory:stock_adjust"), {"product": product.pk, "warehouse": warehouse.pk,
                  "new_quantity": -4, "reason": "x"}).status_code == 200
    assert qty(product, warehouse) == 10
    assert c.post(reverse("inventory:stock_transfer"), {"product": product.pk, "from_warehouse": warehouse.pk,
                  "to_warehouse": warehouse2.pk, "quantity": 4}).status_code == 302
    assert (qty(product, warehouse), qty(product, warehouse2)) == (6, 4)
    r = c.post(reverse("inventory:stock_transfer"), {"product": product.pk, "from_warehouse": warehouse.pk,
               "to_warehouse": warehouse.pk, "quantity": 1})
    assert r.status_code == 200 and b"must differ" in r.content
    assert len(c.get(reverse("inventory:movement_list") + "?type=transfer_out").context["object_list"]) == 1


def test_warehouse_in_use_cannot_be_deleted(login, manager_user, stocked, warehouse):
    r = login(manager_user).post(reverse("inventory:warehouse_delete", args=[warehouse.pk]), follow=True)
    assert "cannot be deleted" in r.content.decode()


# ------------------------------------------------------ warranty + repairs
def test_warranty_and_repair_forms(login, manager_user, product, customer):
    c = login(manager_user)
    ok = {"product": product.pk, "customer": customer.pk, "serial_number": "abc-1", "purchase_date": "2026-01-10",
          "duration_months": 12, "notes": ""}
    assert c.post(reverse("warranty:warranty_create"), ok).status_code == 302
    assert c.post(reverse("warranty:warranty_create"), {**ok, "serial_number": "ABC-1"}).status_code == 200  # duplicate
    assert c.post(reverse("warranty:warranty_create"), {**ok, "serial_number": "N", "purchase_date": "2999-01-01"}).status_code == 200
    assert c.post(reverse("warranty:warranty_create"), {**ok, "serial_number": "N2", "duration_months": 0}).status_code == 200
    r = c.get(reverse("warranty:warranty_list") + "?q=abc-1")
    assert len(r.context["object_list"]) == 1

    rep = {"customer": customer.pk, "product": "", "device_name": "", "serial_number": "", "problem_description": "dead",
           "technician": "", "estimated_cost": "500", "notes": ""}
    assert c.post(reverse("repairs:request_create"), rep).status_code == 200  # no device given
    assert c.post(reverse("repairs:request_create"), {**rep, "device_name": "Old PC"}).status_code == 302
    from repairs.models import ServiceRequest
    sr = ServiceRequest.objects.get()
    c.post(reverse("repairs:request_status", args=[sr.pk]), {"status": "diagnosing", "note": "looking"})
    c.post(reverse("repairs:request_status", args=[sr.pk]), {"status": "delivered"})  # illegal jump
    sr.refresh_from_db()
    assert sr.status == "diagnosing"


def test_dashboard_and_settings(login, admin_user, stocked):
    c = login(admin_user)
    assert b"chart-data" in c.get(reverse("reports:dashboard")).content
    assert c.post(reverse("core:shop_settings"), {"shop_name": "My Shop", "address": "Dhaka", "phone": "017",
                  "email": "", "invoice_footer": "Bye"}).status_code == 302
    assert b"My Shop" in c.get(reverse("reports:dashboard")).content


def test_csrf_is_enforced(admin_user):
    from django.test import Client
    c = Client(enforce_csrf_checks=True)
    c.force_login(admin_user)
    assert c.post(reverse("accounts:logout")).status_code == 403
