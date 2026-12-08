# REST API

Interactive documentation (Swagger UI): **`/api/docs/`** · OpenAPI schema: `/api/schema/`.

**Authentication:** session cookie (browser) or HTTP Basic (scripts/Postman). The API uses the same roles and
permissions as the web UI; `GET` requires the model's *view* permission.

```bash
curl -u manager:'ShopSphere#Demo1' "http://127.0.0.1:8000/api/products/?search=ryzen&ordering=-selling_price"
```

## Endpoints

| Resource | Path | Methods |
|---|---|---|
| Categories, Products, Suppliers, Customers, Warehouses | `/api/categories/` … `/api/warehouses/` | list, create, retrieve, update, delete (search/filter/order query params) |
| Stock levels, Stock ledger | `/api/stock/`, `/api/stock-transactions/` | read-only |
| Stock operations | `POST /api/stock/stock-in/`, `stock-out/`, `adjust/`, `transfer/` | create ledger rows |
| Purchase orders | `/api/purchase-orders/` | list, create, retrieve, `PUT`; `POST …/{id}/submit/ receive/ cancel/` |
| Sales orders | `/api/sales-orders/` | list, create, retrieve, `PUT`; `POST …/{id}/complete/ cancel/` |
| Warranties | `/api/warranties/`, `GET /api/warranties/expiring-soon/` | CRUD |
| Service requests | `/api/service-requests/`, `POST …/{id}/status/` | list, create, retrieve, update |
| Dashboard | `GET /api/reports/dashboard/` | read |

Orders have no `DELETE` (they are cancelled, never erased) and no `PATCH` (nested lines are replaced as a whole).

### Create and complete a sale
```bash
curl -u sales:'ShopSphere#Demo1' -H 'Content-Type: application/json' -X POST http://127.0.0.1:8000/api/sales-orders/ -d '{
  "customer": 1, "warehouse": 1, "payment_method": "mfs", "discount_amount": "500",
  "items": [{"product": 7, "quantity": 2, "unit_price": "4200.00"}]}'

curl -u sales:'ShopSphere#Demo1' -H 'Content-Type: application/json' -X POST \
  http://127.0.0.1:8000/api/sales-orders/12/complete/ -d '{"provider": "bKash", "reference": "8F3K29LQ"}'
```

## Errors
Every error has the same shape:
```json
{"error": {"code": "insufficient_stock", "message": "Insufficient stock for …: 20 available, 100 requested.", "details": null}}
```
| HTTP | Meaning |
|---|---|
| 400 | validation error (`details` lists field errors) or invalid business input |
| 403 | not authenticated / role lacks permission |
| 409 | state conflict: wrong order status, already received/cancelled, **insufficient stock** |
