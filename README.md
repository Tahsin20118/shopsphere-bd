# ShopSphere BD

**Inventory, Sales and Business Management System for computer and electronics retailers in Bangladesh.**

ShopSphere BD helps a small or medium shop track products across warehouses, buy from suppliers, sell to customers,
issue invoices in ৳ (BDT), follow warranties and run a repair desk — with a dashboard and reports on top.
It is a Django + PostgreSQL project built around one idea: **stock numbers must always be explainable and never wrong.**

> Built with Django 6.1, Django REST Framework, PostgreSQL, Bootstrap 5 and Chart.js. MIT licensed.

## Features

| Area | What you get |
|---|---|
| **Products** | SKU/barcode, brand, buying & selling price, image upload (type + size validated), nested categories (cycle-safe), search/filter/sort/pagination |
| **Inventory** | Multiple warehouses, stock-in/out, stock-take adjustments, transfers, low-stock alerts, full movement history |
| **Purchasing** | Suppliers, purchase orders (draft → pending → received/cancelled), goods receiving that can run **only once** |
| **Sales** | Orders with discounts, payment methods (cash, card, bank transfer, bKash/Nagad/Rocket/Upay), printable invoices, guest customers, cancellation that restores stock exactly once |
| **Customers** | Purchase history, lifetime spend, warranties and repairs on one page |
| **Warranty** | Expiry calculation, active / expiring-soon / expired / void status, serial-number lookup |
| **Service centre** | Repair tickets, technician assignment, enforced status workflow, full history log |
| **Reports** | Dashboard + charts, daily/monthly sales, purchases, inventory valuation, low stock, profit *estimate*, CSV export |
| **Security** | Role-based permissions enforced server-side, CSRF, hashed passwords, validated uploads, env-based secrets |
| **API** | REST endpoints for everything, OpenAPI/Swagger docs, uniform error format |

## Screenshots
Screenshots are not committed yet. After running the demo (below) capture the dashboard, product list, sale detail,
invoice and low-stock pages into `docs/screenshots/` and link them here.

## Quick start

Requirements: **Python 3.11+** and **PostgreSQL 14+**.

```bash
git clone <your-fork-url> shopsphere-bd && cd shopsphere-bd
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Create the database (adjust names/password):

```sql
-- psql -U postgres
CREATE USER shopsphere WITH PASSWORD 'choose-a-password' CREATEDB;
CREATE DATABASE shopsphere_bd OWNER shopsphere;
```

Configure and run:

```bash
cp .env.example .env                 # Windows: copy .env.example .env  -> then edit SECRET_KEY and DB_PASSWORD
python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste into SECRET_KEY
python manage.py migrate             # also creates the four role groups
python manage.py seed_demo_data      # optional: realistic demo shop (empty database only)
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. With demo data the users are `admin`, `manager`, `sales`, `inventory`
(password `ShopSphere#Demo1` — **demo only, never use in production**). Without demo data run
`python manage.py createsuperuser` (superusers automatically get the Administrator role).

API docs: <http://127.0.0.1:8000/api/docs/> · Django admin: `/admin/` (administrators only).

**Reset the demo data:** drop and recreate the database (or `python manage.py flush`), then `migrate` and `seed_demo_data` again.

## Roles

| Capability | Administrator | Manager | Sales Staff | Inventory Staff |
|---|:-:|:-:|:-:|:-:|
| Manage users, shop settings | ✅ | – | – | – |
| Products & categories | full | full | view | add / edit / view |
| Warehouses, suppliers | full | full | view warehouses | view |
| Stock in/out, adjust, transfer | ✅ | ✅ | – | ✅ |
| Purchase orders (create, receive) | ✅ | ✅ | – | ✅ |
| Create / complete sales | ✅ | ✅ | ✅ | – |
| Cancel a *completed* sale | ✅ | ✅ | – | – |
| Customers | full | full | add / edit / view | – |
| Warranty, service requests | full | full | add / edit / view | view warranty |
| Dashboard | ✅ | ✅ | ✅ | ✅ |
| Sales/purchase reports, profit estimate | ✅ | ✅ | – | – |
| Inventory & low-stock reports | ✅ | ✅ | – | ✅ |

The matrix lives in [`accounts/roles.py`](accounts/roles.py) and is applied automatically after `migrate`
(or manually: `python manage.py setup_roles`).

## Testing

```bash
pytest                                   # 146 tests against PostgreSQL (needs CREATEDB on the DB user)
coverage run -m pytest && coverage report
ruff check .
```

The suite covers the service layer (including a real two-thread concurrency test for overselling), every page,
the permission matrix, the REST API and regression cases for bugs found during development.

## Project layout

```
config/       settings, root urls
core/         shared base models, exceptions, form helpers, template tags, shared order-edit view
accounts/     custom User with role, role→permission matrix, auth views
products/     Category, Product
inventory/    Warehouse, Stock, StockTransaction (ledger), InventoryService
suppliers/    Supplier            customers/   Customer
purchases/    PurchaseOrder, PurchaseService
sales/        SalesOrder, Payment, Invoice, SalesService, payment strategies
warranty/     Warranty, WarrantyService
repairs/      ServiceRequest, ServiceLog, RepairService
reports/      ReportService (all dashboard/report queries), report views
api/          DRF serializers, viewsets, permissions, error handler
templates/ static/ tests/ docs/
```

More detail: [architecture](docs/architecture.md) · [database design](docs/database-design.md) ·
[design decisions & key ORM queries](docs/design-decisions.md) · [API guide](docs/api.md).

## Business rules worth knowing
- Stock is a ledger: every change is a `StockTransaction`; `Stock.quantity` is the running balance. The database also refuses negative stock.
- Receiving a purchase and completing a sale are **idempotent**: the order row is locked and its status re-checked, so a double click cannot double-count.
- A sale that cannot be fully fulfilled (or whose payment details are invalid) changes **nothing** — no partial deductions.
- Gross profit is an **estimate** (cost snapshot at sale time). **Net profit is not calculated** because the system does not track expenses.
- Mobile-wallet payments (bKash, Nagad, …) are *recorded* with provider + transaction ID; there is no live gateway integration.

## Production notes
- Set `DEBUG=False`, a real `SECRET_KEY`, `ALLOWED_HOSTS`, and serve behind HTTPS. With `DEBUG=False` the app enables secure cookies, HTTPS redirect and a short HSTS period (see `.env.example`).
- `python manage.py check --deploy` reports two optional notices (HSTS subdomains/preload) that are intentionally left off because they are hard to undo.
- Run `collectstatic`, serve `/static/` and `/media/` from the web server (Django does not serve media when `DEBUG=False`), use gunicorn/uvicorn behind nginx.
- Back up PostgreSQL regularly; the stock ledger is your audit trail.
- Bootstrap, icons and Chart.js load from a CDN; vendor them under `static/` for fully offline shops.

## Known limitations / ideas
Partial returns, multi-currency, expense tracking (needed for net profit), FIFO/average costing, barcode-scanner hot-keys,
SMS/e-mail notifications, bulk import/export, API token authentication and an audit log for non-stock edits.

## License
[MIT](LICENSE)
