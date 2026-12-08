# Database design

PostgreSQL is the only supported database. Integrity rules are enforced **in the database** (constraints) as well as in
code, so a bug in a view cannot silently corrupt data.

## ER diagram

```mermaid
erDiagram
    USER ||--o{ STOCK_TRANSACTION : "created_by"
    CATEGORY ||--o{ CATEGORY : "parent"
    CATEGORY ||--o{ PRODUCT : has
    PRODUCT ||--o{ STOCK : "per warehouse"
    WAREHOUSE ||--o{ STOCK : holds
    PRODUCT ||--o{ STOCK_TRANSACTION : ledger
    WAREHOUSE ||--o{ STOCK_TRANSACTION : ledger
    SUPPLIER ||--o{ PURCHASE_ORDER : supplies
    WAREHOUSE ||--o{ PURCHASE_ORDER : "receives into"
    PURCHASE_ORDER ||--|{ PURCHASE_ITEM : contains
    PRODUCT ||--o{ PURCHASE_ITEM : ""
    CUSTOMER |o--o{ SALES_ORDER : "NULL = walk-in"
    WAREHOUSE ||--o{ SALES_ORDER : "sold from"
    SALES_ORDER ||--|{ SALES_ITEM : contains
    PRODUCT ||--o{ SALES_ITEM : ""
    SALES_ORDER ||--o{ PAYMENT : "paid by"
    SALES_ORDER ||--o| INVOICE : issues
    PRODUCT ||--o{ WARRANTY : ""
    CUSTOMER |o--o{ WARRANTY : ""
    CUSTOMER ||--o{ SERVICE_REQUEST : ""
    SERVICE_REQUEST ||--|{ SERVICE_LOG : history
```

## Tables and the rules the database enforces

| Table | Key constraints |
|---|---|
| `products_category` | unique `(parent, name)`; partial unique `name` where parent is NULL; `parent <> id` |
| `products_product` | unique `sku`, unique nullable `barcode`; `purchase_price >= 0`, `selling_price >= 0`; index `(category, is_active)` |
| `inventory_stock` | unique `(product, warehouse)`; **`quantity >= 0`** |
| `inventory_stocktransaction` | `quantity_change <> 0`, `quantity_after >= 0`; indexes `(product, -created_at)`, `(warehouse, -created_at)`, `transaction_type`; append-only (model refuses update/delete) |
| `purchases_purchaseorder` | unique `number`; `subtotal >= 0`, `shipping_cost >= 0`; index `(status, -order_date)` |
| `purchases_purchaseitem` | unique `(order, product)`; `quantity > 0`, `unit_cost >= 0` |
| `sales_salesorder` | unique `number`; `discount >= 0`, `total >= 0`, **`discount <= subtotal`**; indexes on status/date/customer |
| `sales_salesitem` | unique `(order, product)`; `quantity > 0`; `unit_cost` = cost snapshot at completion |
| `sales_payment` | `amount >= 0`; **partial unique `(order)` where status = completed** (one active payment per order) |
| `sales_invoice` | one-to-one with order; unique `invoice_number` |
| `warranty_warranty` | unique `(product, serial_number)`; `duration_months > 0`; index on `expires_on` |
| `repairs_servicerequest` | unique `number`; costs `>= 0` |

## Delete behaviour (foreign keys)
Business history is protected: products, warehouses, customers and suppliers use `PROTECT`, so a record that has
orders, stock or ledger history cannot be deleted (the UI says "mark it inactive instead"). Order items use `CASCADE`
from their order. User references on audit columns use `SET_NULL` so deleting a user never deletes history.

## Document numbers
`PO-000042`, `SO-000042`, `SR-000042` and `INV-<year>-000042` are derived from the primary key, which makes them
unique and race-free without a separate counter table.

## Migrations
Created with `makemigrations`; `makemigrations --check` is clean. Role groups are rebuilt on every `migrate` by a
`post_migrate` handler (`accounts/signals.py`).
