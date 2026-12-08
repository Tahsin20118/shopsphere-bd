# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/) and the project uses
[Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-05

### Added
- Role-based access (Administrator, Manager, Sales Staff, Inventory Staff) using Django groups and permissions.
- Product catalogue with hierarchical categories, SKU/barcode uniqueness and image validation.
- Multi-warehouse inventory built on an append-only stock ledger; stock-in/out, adjustments, transfers, low-stock alerts.
- Purchase orders (draft -> pending -> received / cancelled) with exactly-once stock receiving.
- Sales orders with discounts, pluggable payment methods (cash, card, bank transfer, bKash/Nagad/Rocket/Upay), invoices, and cancellation with stock restore.
- Customers, suppliers, warranty tracking (expiry status, expiring-soon list, serial lookup) and a service/repair centre with status history.
- Dashboard with Chart.js charts, sales/purchase/inventory/profit-estimate reports and CSV export.
- REST API with OpenAPI documentation (`/api/docs/`) and a consistent error format.
- `seed_demo_data` management command and a 140+ test suite (about 97% line coverage).
