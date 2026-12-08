from datetime import date
from decimal import Decimal

import pytest
from django.test import Client

from accounts.models import User
from customers.models import Customer
from inventory.models import Warehouse
from inventory.services import InventoryService
from products.models import Category, Product
from suppliers.models import Supplier


def make_user(username, role, password="pass12345!X"):
    return User.objects.create_user(username=username, password=password, role=role)


@pytest.fixture
def admin_user(db):
    return make_user("admin1", User.Role.ADMIN)


@pytest.fixture
def manager_user(db):
    return make_user("manager1", User.Role.MANAGER)


@pytest.fixture
def sales_user(db):
    return make_user("sales1", User.Role.SALES)


@pytest.fixture
def inventory_user(db):
    return make_user("inventory1", User.Role.INVENTORY)


@pytest.fixture
def login(db):
    """login(user) -> logged-in test Client."""
    def _login(user):
        client = Client()
        client.force_login(user)
        return client
    return _login


@pytest.fixture
def category(db):
    return Category.objects.create(name="Laptops")


@pytest.fixture
def product(category):
    return Product.objects.create(
        name="Dell Inspiron 15", sku="dell-insp-15", category=category, brand="Dell",
        purchase_price=Decimal("60000"), selling_price=Decimal("72000"), min_stock_level=3,
    )


@pytest.fixture
def product2(category):
    return Product.objects.create(
        name="Logitech Mouse", sku="LOGI-M1", category=category, brand="Logitech",
        purchase_price=Decimal("500"), selling_price=Decimal("750"), min_stock_level=5,
    )


@pytest.fixture
def warehouse(db):
    return Warehouse.objects.create(name="Dhaka Main", code="dhk")


@pytest.fixture
def warehouse2(db):
    return Warehouse.objects.create(name="Chattogram Branch", code="ctg")


@pytest.fixture
def supplier(db):
    return Supplier.objects.create(company_name="Star Tech Distribution", city="Dhaka")


@pytest.fixture
def customer(db):
    return Customer.objects.create(name="Rahim Uddin", phone="01711000000")


@pytest.fixture
def stocked(product, warehouse):
    """The spec's example: a product with 20 units in the main warehouse."""
    InventoryService.stock_in(product=product, warehouse=warehouse, quantity=20, note="opening")
    return product


TODAY = date(2026, 6, 15)
