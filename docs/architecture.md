# Architecture

ShopSphere BD is a **modular monolith**: one Django project, one database, one deployable unit, split into
focused apps. For a single shop this is simpler to run and reason about than microservices, and the app boundaries
leave room to split later.

```
 Browser / API client
        |
   views.py  /  api/views.py        <- thin: parse input, check permission, call a service, render/serialize
        |
   services.py                       <- business rules + transactions (the only write path for stock/orders)
        |
   models.py  +  selectors.py        <- data and read-side queries (aggregation lives in the database)
        |
   PostgreSQL                        <- constraints are the last line of defence
```

## Layers
- **Views / viewsets** never contain business rules. They translate `DomainError` into a flash message (HTML) or a
  JSON error (API).
- **Services** (`InventoryService`, `PurchaseService`, `SalesService`, `PaymentService`, `WarrantyService`,
  `RepairService`, `ReportService`) own transactions, locking and validation. HTML views and the REST API call the
  *same* service methods, so both enforce identical rules.
- **Selectors / report queries** return annotated querysets; totals are computed with `Sum`/`Count`, not Python loops.

## OOP where it earns its place
| Principle | Where |
|---|---|
| Abstraction + polymorphism | `PaymentProcessor` (ABC) with `Cash`, `Card`, `BankTransfer`, `MobileFinancialService` strategies in `sales/payments.py` |
| Encapsulation | `InventoryService` is the only code that changes stock; ledger rows are immutable |
| Inheritance | `TimeStampedModel`, `NumberedDocument` (PO/SO/SR numbering), `OrderEditView` (shared purchase/sales form flow), `SearchListView`, `ProtectedDeleteView` |
| Composition | `SalesService.complete_order` composes `InventoryService` + `PaymentService` + `Invoice` in one transaction |
| Value object | `OrderLine` dataclass passes order lines between forms/serializers and services |

## Request flow: completing a sale
1. `POST /sales/<id>/complete/` -> permission `sales.complete_salesorder`.
2. `SalesService.complete_order` opens `transaction.atomic()`, locks the order row (`SELECT … FOR UPDATE`), re-checks `status == pending`.
3. For each line (ordered by product id) `InventoryService.record_movement` locks the stock row, checks the balance, updates it and appends a ledger row.
4. `PaymentService` validates details with the chosen strategy and stores the `Payment`.
5. An `Invoice` is created and the order becomes `completed`.
6. Any exception rolls the **whole** transaction back: no stock is deducted, no payment or invoice remains.

## Security model
Roles are Django groups holding model permissions; every view uses `PermissionRequiredMixin` (anonymous -> login,
authenticated without permission -> 403), the API uses `DjangoModelPermissions` extended with view permissions, and the
sidebar only hides links cosmetically. CSRF protection is on for all POSTs (logout is POST-only), passwords use Django's
hashers and validators, uploads are validated for extension, content (Pillow) and size, and secrets come from `.env`.
Accounts are created by administrators only; there is no open self-registration.
