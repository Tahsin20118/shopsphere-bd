"""Populate the database with realistic demo data (Bangladeshi computer/electronics shop).

Everything goes through the normal service layer (PurchaseService, SalesService,
...), so stock levels, the ledger, payments and invoices are fully consistent.
Sales are back-dated over the last ~75 days so dashboards and reports have history.

Company and customer names are fictional.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from core.dto import OrderLine
from core.models import ShopSettings
from customers.models import Customer
from inventory.models import StockTransaction, Warehouse
from inventory.services import InventoryService
from products.models import Category, Product
from purchases.models import PurchaseOrder
from purchases.services import PurchaseService
from repairs.models import ServiceRequest
from repairs.services import RepairService
from sales.models import Invoice, Payment, SalesOrder
from sales.services import SalesService
from suppliers.models import Supplier
from warranty.services import WarrantyService

CATEGORIES = {
    "Laptops": ["Gaming Laptops", "Business Laptops"],
    "Desktops & Components": ["RAM", "SSD & Storage", "Processors"],
    "Monitors": [],
    "Networking": [],
    "Mobile Phones": [],
    "Accessories": [],
}

# name, sku, category, brand, purchase, selling, min_stock, initial_qty
PRODUCTS = [
    ("Acer Aspire 5 15.6\" i5 12th Gen", "LAP-ACER-A5", "Business Laptops", "Acer", 58500, 67500, 4, 14),
    ("Lenovo IdeaPad Slim 3 Ryzen 5", "LAP-LEN-IP3", "Business Laptops", "Lenovo", 54000, 62500, 4, 12),
    ("HP 250 G9 Core i3", "LAP-HP-250", "Business Laptops", "HP", 41000, 47500, 4, 10),
    ("ASUS TUF Gaming F15 RTX 3050", "LAP-ASUS-F15", "Gaming Laptops", "ASUS", 99000, 114000, 3, 6),
    ("MSI Thin GF63 RTX 4050", "LAP-MSI-GF63", "Gaming Laptops", "MSI", 108000, 124500, 2, 4),
    ("Kingston Fury 16GB DDR4 3200MHz", "RAM-KNG-16", "RAM", "Kingston", 3300, 4200, 10, 40),
    ("Corsair Vengeance 32GB DDR5 5600", "RAM-COR-32", "RAM", "Corsair", 10500, 12800, 5, 14),
    ("Samsung 980 500GB NVMe SSD", "SSD-SAM-500", "SSD & Storage", "Samsung", 5600, 6900, 8, 30),
    ("WD Blue 1TB SATA SSD", "SSD-WD-1TB", "SSD & Storage", "Western Digital", 7800, 9400, 6, 18),
    ("Seagate Barracuda 2TB HDD", "HDD-SEA-2TB", "SSD & Storage", "Seagate", 5200, 6300, 6, 15),
    ("Intel Core i5-12400F Processor", "CPU-INT-12400F", "Processors", "Intel", 15500, 18200, 4, 10),
    ("AMD Ryzen 5 5600 Processor", "CPU-AMD-5600", "Processors", "AMD", 12800, 15200, 4, 9),
    ("Dell 24\" P2422H IPS Monitor", "MON-DELL-24", "Monitors", "Dell", 17500, 20500, 4, 11),
    ("LG 27\" UltraGear 144Hz Monitor", "MON-LG-27", "Monitors", "LG", 24500, 28500, 3, 7),
    ("TP-Link Archer C6 AC1200 Router", "NET-TPL-C6", "Networking", "TP-Link", 3100, 3900, 8, 25),
    ("TP-Link TL-SG108 8-Port Switch", "NET-TPL-SG108", "Networking", "TP-Link", 1450, 1900, 6, 16),
    ("Xiaomi Redmi Note 13 8/256GB", "MOB-XIA-RN13", "Mobile Phones", "Xiaomi", 23500, 27500, 5, 12),
    ("Samsung Galaxy A15 6/128GB", "MOB-SAM-A15", "Mobile Phones", "Samsung", 19800, 23000, 5, 10),
    ("Logitech B170 Wireless Mouse", "ACC-LOG-B170", "Accessories", "Logitech", 520, 750, 12, 60),
    ("A4Tech KR-85 Keyboard", "ACC-A4T-KR85", "Accessories", "A4Tech", 480, 700, 12, 3),   # low stock on purpose
    ("Havit HV-H2002d Headphone", "ACC-HAV-2002", "Accessories", "Havit", 1250, 1750, 8, 5),  # low stock on purpose
]

SUPPLIERS = [
    ("Dhaka Tech Distribution Ltd", "Mahmudul Hasan", "01711-223344", "Dhaka"),
    ("Bengal Electronics Wholesale", "Sharmin Akter", "01819-556677", "Dhaka"),
    ("Padma Computers Trading", "Rafiqul Islam", "01922-887766", "Chattogram"),
]

CUSTOMERS = [
    ("Rahim Uddin", "01711-000111"), ("Nusrat Jahan", "01811-222333"), ("Tanvir Ahmed", "01911-444555"),
    ("Farzana Yasmin", "01611-666777"), ("Kamal Hossain", "01511-888999"), ("Shirin Sultana", "01712-345678"),
    ("Mizanur Rahman", "01813-456789"), ("Anika Tabassum", "01914-567890"),
]

PAYMENTS = [("cash", "", ""), ("cash", "", ""), ("card", "POS{:05d}", ""), ("bank_transfer", "BT-{:06d}", ""),
            ("mfs", "TX{:07d}", "bKash"), ("mfs", "NG{:07d}", "Nagad")]


class Command(BaseCommand):
    help = "Create demo users, products, stock, purchases, sales, warranties and repairs."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="ShopSphere#Demo1",
                            help="Password for the demo users (demo only - never use in production).")

    def handle(self, *args, **options):
        if Product.objects.exists():
            raise CommandError("The database already contains products. Seed an empty database "
                               "(see README: 'Reset the demo data').")
        with transaction.atomic():  # all-or-nothing: a failure leaves the database untouched
            users = self._seed(options["password"])
        # Report success only after the transaction has committed.
        self.stdout.write(self.style.SUCCESS("Demo data created."))
        self.stdout.write(f"  Users (password: {options['password']}):")
        for u in ("admin", "manager", "sales", "inventory"):
            self.stdout.write(f"    {u:<10} -> {users[u].get_role_display()}")

    def _seed(self, password):
        rng = random.Random(2026)
        now = timezone.now()

        ShopSettings.objects.update_or_create(pk=1, defaults=dict(
            shop_name="Digital Bazar BD", address="Level 3, Elephant Road, Dhaka-1205",
            phone="01700-000000", email="hello@digitalbazar.example",
            invoice_footer="Thank you! Warranty claims require this invoice."))

        users = {}
        for username, role, first, last in [
            ("admin", User.Role.ADMIN, "Admin", "User"), ("manager", User.Role.MANAGER, "Maliha", "Rahman"),
            ("sales", User.Role.SALES, "Sabbir", "Khan"), ("inventory", User.Role.INVENTORY, "Imran", "Ali")]:
            user = User.objects.create_user(username=username, password=password, role=role,
                                            first_name=first, last_name=last, email=f"{username}@digitalbazar.example")
            users[username] = user
        manager, sales_user, inv_user = users["manager"], users["sales"], users["inventory"]

        main = Warehouse.objects.create(name="Dhaka Main Warehouse", code="DHK-MAIN", city="Dhaka",
                                        address="Elephant Road, Dhaka")
        branch = Warehouse.objects.create(name="Chattogram Branch", code="CTG-01", city="Chattogram",
                                          address="GEC Circle, Chattogram")

        cats = {}
        for parent_name, children in CATEGORIES.items():
            parent = Category.objects.create(name=parent_name)
            cats[parent_name] = parent
            for child in children:
                cats[child] = Category.objects.create(name=child, parent=parent)

        suppliers = [Supplier.objects.create(company_name=n, contact_person=c, phone=p, city=city)
                     for n, c, p, city in SUPPLIERS]
        customers = [Customer.objects.create(name=n, phone=p) for n, p in CUSTOMERS]

        products = []
        for name, sku, cat, brand, buy, sell, min_stock, _ in PRODUCTS:
            products.append(Product.objects.create(
                name=name, sku=sku, category=cats[cat], brand=brand, purchase_price=Decimal(buy),
                selling_price=Decimal(sell), min_stock_level=min_stock))

        # --- purchases: received (back-dated) so there is stock to sell
        start = (now - timedelta(days=80)).date()
        for i, supplier in enumerate(suppliers):
            chunk = [(p, row) for p, row in zip(products, PRODUCTS) if products.index(p) % 3 == i]
            lines = [OrderLine(p, row[7] + 30, Decimal(row[4])) for p, row in chunk]
            po = PurchaseService.create_order(supplier=supplier, warehouse=main, lines=lines, order_date=start,
                                              user=inv_user, submit=True, shipping_cost=Decimal("2500"))
            PurchaseService.receive(po, user=inv_user)
            self._backdate_purchase(po, now - timedelta(days=80))
        # branch stock via a transfer, an adjustment and a manual stock-in
        InventoryService.transfer(product=products[5], from_warehouse=main, to_warehouse=branch, quantity=15,
                                  user=inv_user, note="Branch opening stock")
        by_sku = {p.sku: p for p in products}
        phone = by_sku["MOB-SAM-A15"]
        InventoryService.adjust_to(product=phone, warehouse=main,
                                   new_quantity=InventoryService.available(phone, main) - 2,
                                   user=inv_user, reason="Stock-take: 2 units damaged")
        # bring two accessories below their minimum on purpose (shows the low-stock features)
        low_a, low_b = by_sku["ACC-A4T-KR85"], by_sku["ACC-HAV-2002"]
        for p in (low_a, low_b):
            InventoryService.adjust_to(product=p, warehouse=main, new_quantity=3, user=inv_user,
                                       reason="Demo: low stock")

        # open purchase orders
        PurchaseService.create_order(supplier=suppliers[0], warehouse=main, order_date=now.date(), user=inv_user,
                                     lines=[OrderLine(low_a, 40, Decimal("480"))], submit=True)
        PurchaseService.create_order(supplier=suppliers[1], warehouse=main, order_date=now.date(), user=inv_user,
                                     lines=[OrderLine(low_b, 25, Decimal("1250"))], submit=False)

        # --- sales: ~45 completed sales spread over the last 75 days
        sellable = [p for p in products if p.pk not in (low_a.pk, low_b.pk)]
        for n in range(45):
            when = now - timedelta(days=rng.randint(0, 75), hours=rng.randint(0, 9), minutes=rng.randint(0, 59))
            picks = rng.sample(sellable, rng.choice([1, 1, 2, 3]))
            lines = []
            for p in picks:
                qty = rng.randint(1, 3) if p.selling_price < 10000 else 1
                price = p.selling_price - rng.choice([0, 0, 0, 100, 200])
                lines.append(OrderLine(p, qty, price))
            subtotal = sum(item.quantity * item.unit_price for item in lines)
            discount = Decimal(rng.choice([0, 0, 0, 100, 250, 500])) if subtotal > 1000 else Decimal(0)
            method, ref, provider = rng.choice(PAYMENTS)
            customer = rng.choice(customers + [None, None])
            order = SalesService.create_order(warehouse=main, lines=lines, user=sales_user, customer=customer,
                                              discount=discount, payment_method=method)
            order = SalesService.complete_order(order, user=sales_user, payment_method=method,
                                                reference=ref.format(n + 1000) if ref else "", provider=provider)
            self._backdate_sale(order, when)
            if n == 7:  # one cancelled completed sale, for the cancellation flow
                SalesService.cancel_order(order, user=manager)
        # a couple of pending orders
        for p in sellable[:2]:
            SalesService.create_order(warehouse=main, lines=[OrderLine(p, 1, p.selling_price)], user=sales_user,
                                      customer=customers[0], payment_method="cash")

        # --- warranties
        for p, c, serial, days_ago, months in [
            (products[0], customers[0], "ACR-5521-0091", 40, 12), (products[3], customers[1], "ASU-F15-7712", 300, 12),
            (products[12], customers[2], "DEL-P24-3340", 350, 12), (products[16], customers[3], "XIA-RN13-9981", 15, 6),
            (products[7], customers[4], "SAM-980-1120", 500, 24), (products[13], customers[5], "LG-UG27-4470", 335, 12)]:
            WarrantyService.register(product=p, customer=c, serial_number=serial,
                                     purchase_date=(now - timedelta(days=days_ago)).date(), duration_months=months)

        # --- service center
        req1 = RepairService.create_request(customer=customers[1], product=products[3], serial_number="ASU-F15-7712",
                                            problem_description="Fan noise and overheating under load.",
                                            technician=inv_user, estimated_cost=Decimal(1800), user=sales_user)
        RepairService.change_status(req1, ServiceRequest.Status.DIAGNOSING, user=inv_user, note="Thermal paste dried out")
        RepairService.change_status(req1, ServiceRequest.Status.IN_PROGRESS, user=inv_user)
        RepairService.create_request(customer=customers[4], device_name="Dell Optiplex 3070 (not ours)",
                                            problem_description="No power.", estimated_cost=Decimal(2500), user=sales_user)
        req3 = RepairService.create_request(customer=customers[2], product=products[12], serial_number="DEL-P24-3340",
                                            problem_description="Dead pixels on the left edge.", estimated_cost=Decimal(0), user=sales_user)
        RepairService.change_status(req3, ServiceRequest.Status.DIAGNOSING, user=inv_user)
        RepairService.change_status(req3, ServiceRequest.Status.COMPLETED, user=inv_user,
                                    final_cost=Decimal(0), note="Replaced under warranty")
        return users

    # -- seed-only helpers: back-date rows so reports show history ------------------
    @staticmethod
    def _backdate_sale(order, when):
        SalesOrder.objects.filter(pk=order.pk).update(created_at=when, completed_at=when)
        Invoice.objects.filter(order=order).update(issued_at=when)
        Payment.objects.filter(order=order).update(paid_at=when)
        StockTransaction.objects.filter(reference=order.number).update(created_at=when)

    @staticmethod
    def _backdate_purchase(po, when):
        PurchaseOrder.objects.filter(pk=po.pk).update(received_at=when)
        StockTransaction.objects.filter(reference=po.number).update(created_at=when)
