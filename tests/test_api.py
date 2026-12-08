
import pytest
from rest_framework.test import APIClient

from inventory.services import InventoryService
from sales.models import SalesOrder

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(db):
    def _api(user=None):
        client = APIClient()
        if user:
            client.force_authenticate(user)
        return client
    return _api


def qty(p, w):
    return InventoryService.available(p, w)


def test_unauthenticated_requests_are_rejected(api):
    r = api().get("/api/products/")
    assert r.status_code == 403 and r.json()["error"]["code"] in ("not_authenticated", "permission_denied")


def test_error_shape_is_consistent(api, manager_user, category):
    r = api(manager_user).post("/api/products/", {"name": "x"}, format="json")
    body = r.json()
    assert r.status_code == 400 and body["error"]["code"] == "validation_error"
    assert "sku" in body["error"]["details"] and body["error"]["message"]


def test_product_crud_search_filter_and_stock(api, manager_user, category, stocked):
    c = api(manager_user)
    created = c.post("/api/products/", {"name": "Mouse", "sku": "ms-1", "barcode": "", "category": category.pk,
                     "purchase_price": "100", "selling_price": "150", "min_stock_level": 2}, format="json")
    assert created.status_code == 201 and created.json()["sku"] == "MS-1" and created.json()["barcode"] is None
    dup = c.post("/api/products/", {"name": "Dup", "sku": "MS-1", "category": category.pk}, format="json")
    assert dup.status_code == 400
    assert c.post("/api/products/", {"name": "Bad", "sku": "B", "category": category.pk, "selling_price": "-1"},
                  format="json").status_code == 400
    listing = c.get("/api/products/?search=dell&ordering=-total_stock").json()
    assert listing["count"] == 1 and listing["results"][0]["total_stock"] == 20
    assert c.get(f"/api/products/?category={category.pk}&is_active=true").json()["count"] == 2
    assert c.patch(f"/api/products/{created.json()['id']}/", {"selling_price": "175"}, format="json").status_code == 200
    assert c.delete(f"/api/products/{created.json()['id']}/").status_code == 204


def test_role_permissions_on_api(api, sales_user, inventory_user, manager_user, product, warehouse):
    assert api(sales_user).get("/api/products/").status_code == 200
    assert api(sales_user).post("/api/products/", {}, format="json").status_code == 403
    assert api(sales_user).delete(f"/api/products/{product.pk}/").status_code == 403
    assert api(sales_user).get("/api/purchase-orders/").status_code == 403
    assert api(inventory_user).get("/api/sales-orders/").status_code == 403
    assert api(inventory_user).get("/api/reports/dashboard/").status_code == 200
    body = {"product": product.pk, "warehouse": warehouse.pk, "quantity": 5}
    assert api(sales_user).post("/api/stock/stock-in/", body, format="json").status_code == 403
    assert api(inventory_user).post("/api/stock/stock-in/", body, format="json").status_code == 201
    assert api(inventory_user).post("/api/stock/adjust/", {**body, "new_quantity": 3, "reason": "count"}, format="json").status_code == 201
    assert api(manager_user).get("/api/stock-transactions/").json()["count"] == 2


def test_stock_endpoints_and_conflict_status(api, inventory_user, manager_user, stocked, warehouse, warehouse2):
    c = api(inventory_user)
    r = c.post("/api/stock/stock-out/", {"product": stocked.pk, "warehouse": warehouse.pk, "quantity": 99}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert qty(stocked, warehouse) == 20
    r = c.post("/api/stock/transfer/", {"product": stocked.pk, "from_warehouse": warehouse.pk,
               "to_warehouse": warehouse2.pk, "quantity": 6}, format="json")
    assert r.status_code == 201 and len(r.json()) == 2
    assert (qty(stocked, warehouse), qty(stocked, warehouse2)) == (14, 6)
    assert c.post("/api/stock/transfer/", {"product": stocked.pk, "from_warehouse": warehouse.pk,
                  "to_warehouse": warehouse.pk, "quantity": 1}, format="json").status_code == 400
    assert c.get("/api/stock/").json()["count"] == 2
    assert c.put("/api/stock/1/", {}, format="json").status_code == 403   # no change_stock permission
    assert api(manager_user).put("/api/stock/1/", {}, format="json").status_code == 405  # read-only even if allowed


def test_purchase_order_lifecycle_over_api(api, manager_user, inventory_user, sales_user, stocked, supplier, warehouse):
    c = api(manager_user)
    payload = {"supplier": supplier.pk, "warehouse": warehouse.pk, "order_date": "2026-06-01", "shipping_cost": "100",
               "submit": True, "items": [{"product": stocked.pk, "quantity": 10, "unit_price": "61000"}]}
    r = c.post("/api/purchase-orders/", payload, format="json")
    assert r.status_code == 201
    po = r.json()
    assert po["status"] == "pending" and po["total"] == "610100.00" and po["number"].startswith("PO-")
    assert api(sales_user).post(f"/api/purchase-orders/{po['id']}/receive/").status_code == 403
    assert api(inventory_user).post(f"/api/purchase-orders/{po['id']}/receive/").status_code == 200
    assert qty(stocked, warehouse) == 30
    again = c.post(f"/api/purchase-orders/{po['id']}/receive/")
    assert again.status_code == 409 and again.json()["error"]["code"] == "invalid_state"
    assert qty(stocked, warehouse) == 30
    assert c.delete(f"/api/purchase-orders/{po['id']}/").status_code == 405
    assert c.put(f"/api/purchase-orders/{po['id']}/", payload, format="json").status_code == 409  # received => locked
    bad = c.post("/api/purchase-orders/", {**payload, "items": []}, format="json")
    assert bad.status_code == 400


def test_sales_order_lifecycle_over_api(api, manager_user, sales_user, stocked, customer, warehouse):
    payload = {"customer": customer.pk, "warehouse": warehouse.pk, "payment_method": "card", "discount_amount": "500",
               "items": [{"product": stocked.pk, "quantity": 5, "unit_price": "72000"}]}
    s = api(sales_user)
    r = s.post("/api/sales-orders/", payload, format="json")
    assert r.status_code == 201 and r.json()["total_amount"] == "359500.00" and r.json()["status"] == "pending"
    oid = r.json()["id"]
    assert s.post(f"/api/sales-orders/{oid}/complete/", {"reference": ""}, format="json").status_code == 400  # card needs ref
    assert qty(stocked, warehouse) == 20
    ok = s.post(f"/api/sales-orders/{oid}/complete/", {"reference": "AUTH1234"}, format="json")
    assert ok.status_code == 200 and ok.json()["status"] == "completed" and ok.json()["invoice_number"].startswith("INV-")
    assert qty(stocked, warehouse) == 15
    assert s.post(f"/api/sales-orders/{oid}/complete/", {}, format="json").status_code == 409
    assert s.post(f"/api/sales-orders/{oid}/cancel/").status_code == 403          # sales staff: not allowed
    assert qty(stocked, warehouse) == 15
    assert api(manager_user).post(f"/api/sales-orders/{oid}/cancel/").status_code == 200
    assert qty(stocked, warehouse) == 20
    assert api(manager_user).post(f"/api/sales-orders/{oid}/cancel/").status_code == 409
    assert qty(stocked, warehouse) == 20
    assert SalesOrder.objects.get(pk=oid).payments.get().status == "refunded"


def test_oversell_over_api_is_rejected(api, sales_user, stocked, warehouse):
    s = api(sales_user)
    oid = s.post("/api/sales-orders/", {"warehouse": warehouse.pk, "items": [
        {"product": stocked.pk, "quantity": 100, "unit_price": "1"}]}, format="json").json()["id"]
    r = s.post(f"/api/sales-orders/{oid}/complete/", {}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "insufficient_stock"
    assert qty(stocked, warehouse) == 20


def test_warranty_and_repair_api(api, manager_user, product, customer):
    c = api(manager_user)
    w = c.post("/api/warranties/", {"product": product.pk, "customer": customer.pk, "serial_number": "sn-9",
               "purchase_date": "2026-01-31", "duration_months": 1}, format="json")
    assert w.status_code == 201 and w.json()["expires_on"] == "2026-02-28" and w.json()["serial_number"] == "SN-9"
    assert c.post("/api/warranties/", {"product": product.pk, "serial_number": "SN-9", "purchase_date": "2026-01-31",
                  "duration_months": 1}, format="json").status_code == 400
    assert c.get("/api/warranties/expiring-soon/").status_code == 200

    r = c.post("/api/service-requests/", {"customer": customer.pk, "device_name": "PC", "problem_description": "dead"}, format="json")
    assert r.status_code == 201 and r.json()["status"] == "received" and len(r.json()["logs"]) == 1
    sid = r.json()["id"]
    assert c.post(f"/api/service-requests/{sid}/status/", {"status": "completed"}, format="json").status_code == 409
    assert c.post(f"/api/service-requests/{sid}/status/", {"status": "diagnosing"}, format="json").status_code == 200
    assert c.post("/api/service-requests/", {"customer": customer.pk, "problem_description": "x"}, format="json").status_code == 400


def test_dashboard_and_docs(api, manager_user, stocked):
    data = api(manager_user).get("/api/reports/dashboard/").json()
    assert set(data) == {"stats", "low_stock_count", "low_stock", "charts"}
    assert api().get("/api/schema/").status_code == 200
    assert api().get("/api/docs/").status_code == 200


def test_values_that_would_break_db_constraints_are_rejected_cleanly(api, manager_user, product, customer):
    """Regression: these used to pass validation and crash with a 500 IntegrityError."""
    c = api(manager_user)
    assert c.post("/api/products/", {"name": "x", "sku": "NEG", "category": product.category_id,
                  "purchase_price": "-1"}, format="json").status_code == 400
    assert c.post("/api/warranties/", {"product": product.pk, "serial_number": "Z", "purchase_date": "2026-01-01",
                  "duration_months": 0}, format="json").status_code == 400
    assert c.post("/api/service-requests/", {"customer": customer.pk, "device_name": "PC", "problem_description": "x",
                  "estimated_cost": "-5"}, format="json").status_code == 400
