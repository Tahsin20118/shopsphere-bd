# Design decisions and key ORM queries

Written as a study guide: each decision states the problem, the choice, the trade-off and where to find it in code.

## 1. Stock is a ledger, not a number
**Problem.** If `quantity` is simply overwritten, nobody can explain why it is 17 and not 20.
**Choice.** Every change appends a `StockTransaction` (signed `quantity_change`, plus `quantity_after`). `Stock.quantity` is the
running balance, always equal to the sum of its ledger rows (the seeder and tests assert this).
**Trade-off.** Two writes per movement, but history is auditable and mistakes are corrected by a *new* row, never an edit.
The model refuses `save()` on existing rows and `delete()`. *Code:* `inventory/models.py`, `inventory/services.py`.

## 2. One writer: `InventoryService`
Views, API, purchasing and sales never touch `Stock.quantity`. Centralising the rule ("balance cannot go below zero,
log every movement, lock the row") means it exists in exactly one place.

## 3. Atomic transactions and row locks
```python
@classmethod
@transaction.atomic
def record_movement(cls, *, product, warehouse, quantity_change, transaction_type, ...):
    stock = cls._lock(product, warehouse)        # SELECT ... FOR UPDATE
    return cls._write(stock, quantity_change, ...)
```
```python
Stock.objects.select_for_update().get(product=product, warehouse=warehouse)
```
Two cashiers selling the last 8 of 10 units at once: without the lock both read 10 and both succeed. With
`select_for_update()` the second waits, then sees 2 and fails. `test_concurrent_sales_cannot_oversell` proves it with two real threads.

## 4. Defence in depth for negative stock
1. `InventoryService._write` raises `InsufficientStockError` (friendly message, nothing written).
2. Database `CHECK (quantity >= 0)` on `inventory_stock`, so even a buggy script cannot store negative stock.
*Decision:* the spec allowed an "authorised negative adjustment" exception. I chose **never allow negative stock** — it keeps
the invariant simple and the ledger trustworthy. If a shop truly needs it, drop the constraint and add a permission-gated flag.

## 5. Idempotent state changes (double-click safe)
```python
order = PurchaseOrder.objects.select_for_update().get(pk=order.pk)   # re-read under lock
if order.status != Status.PENDING:
    raise InvalidStateError(...)
```
The status is checked *after* taking the lock, so the second of two simultaneous "Receive" clicks sees `received` and is rejected.
The same pattern guards `complete_order`, `cancel_order`, repair status changes. Cancelling a completed sale restores stock once;
a second cancel raises instead of adding stock again.

## 6. All-or-nothing sales
`complete_order` puts stock deduction for every line, the payment, the invoice and the status change in one
`transaction.atomic()`. If line 3 of 5 lacks stock, or the card reference is missing, the exception rolls back lines 1–2 too.
Lines are processed in `product_id` order, and transfers lock the two warehouses in `warehouse_id` order, so concurrent
operations queue instead of **deadlocking**.

## 7. Payment strategies
`PaymentProcessor` (ABC) -> `CashPayment`, `CardPayment`, `BankTransferPayment`, `MobileFinancialServicePayment`. Adding a
method is one new class + registry entry; `PaymentService` is untouched. Bangladesh-specific: MFS requires provider
(bKash/Nagad/Rocket/Upay) and transaction ID. These are *recorded*, not processed through a live gateway.

## 8. Cost snapshot on `SalesItem.unit_cost`
Profit must not change when a later purchase changes the product's cost. The cost is copied when the sale **completes**.
Reports therefore label gross profit an *estimate*, and **net profit is not shown at all**: it needs expenses the system does not record.

## 9. Money and numbers
`DecimalField` everywhere (never float); `CHECK` constraints for non-negative amounts and `discount <= subtotal`;
`bdt` template filter formats lakh/crore grouping (`৳ 12,34,567.50`). Document numbers come from the primary key
(`PO-000042`) so they are unique without a counter table.

## 10. Roles = groups + permissions, checked on the server
`User.role` is the single source of truth and syncs the user into a Group on save. Groups hold ordinary Django permissions plus a few
custom ones (`adjust_stock`, `receive_purchaseorder`, `complete_salesorder`, `cancel_salesorder`, report permissions). Views use
`PermissionRequiredMixin`; the API extends `DjangoModelPermissions` so `GET` also needs `view_*`.
Cancelling a *completed* sale is a business rule inside the service (sales staff may cancel pending orders only).
No open registration: admins create accounts.

## 11. Thin views, shared flow
`OrderEditView` implements create/edit for "header form + product lines" once; purchases and sales supply only the forms and the
service call. Order lines are validated by a formset (no duplicates, at least one line) *and again* by the service, because
the API reaches the service without the formset.

## 12. Validation lives at three levels
Form/serializer (friendly messages) -> service (business rules) -> database constraints. A regression found by the tests:
a negative price passed the API serializer and hit the DB constraint as a 500; model validators now stop it at the first level.

---

# Key ORM queries (with the SQL idea behind them)

### Total stock per product — one query, no N+1
```python
Product.objects.annotate(total_stock=Coalesce(Sum("stock_records__quantity"), 0))
```
`LEFT JOIN inventory_stock … GROUP BY product.id`, `COALESCE(SUM(quantity), 0)`. Products without stock rows get `0` instead of `NULL`.
Annotated querysets lose `Meta.ordering`, so list views add `.order_by("name")` explicitly (otherwise pagination is unstable).

### Low-stock products — compare two columns in the database
```python
products_with_total_stock().filter(is_active=True, total_stock__lte=F("min_stock_level"))
```
`F()` references another column; the comparison runs in SQL, not Python.

### Inventory value at cost
```python
Stock.objects.aggregate(total=Coalesce(Sum(ExpressionWrapper(
    F("quantity") * F("product__purchase_price"),
    output_field=DecimalField(max_digits=16, decimal_places=2))), Decimal("0")))
```
`SUM(quantity * purchase_price)` across a join. `ExpressionWrapper` states the result type, which Django cannot infer when
multiplying an integer by a decimal; `Coalesce(..., Decimal("0"))` avoids mixing int and Decimal.

### Safe relative update
```python
Stock.objects.filter(pk=stock.pk).update(quantity=F("quantity") + delta)
```
`UPDATE … SET quantity = quantity + delta` — computed by the database, never from a stale Python value.

### Order totals computed in the database
```python
self.items.aggregate(total=Sum(F("quantity") * F("unit_price")))
```

### Customer lifetime value with conditional aggregates
```python
Customer.objects.annotate(
    order_count=Count("sales_orders", filter=Q(sales_orders__status="completed"), distinct=True),
    total_purchases=Coalesce(Sum("sales_orders__total_amount", filter=Q(sales_orders__status="completed")), Decimal("0")))
```
`SUM(...) FILTER (WHERE status = 'completed')`: cancelled/pending orders are excluded, yet customers with no orders still appear.

### Sales per day / month for charts
```python
SalesOrder.objects.filter(status="completed", completed_at__date__gte=start)
    .annotate(day=TruncDate("completed_at"))        # or TruncMonth for the dashboard chart
    .values("day").annotate(orders=Count("id"), revenue=Sum("total_amount")).order_by("day")
```
`values()` before `annotate()` produces `GROUP BY day`. `__date` and `TruncDate` honour the `Asia/Dhaka` time zone.

### Estimated gross profit
```python
revenue = SalesOrder(completed).aggregate(Sum("total_amount"))
cogs    = SalesItem(order completed).aggregate(Sum(F("quantity") * F("unit_cost")))
gross_profit = revenue - cogs        # net profit deliberately not computed
```
Revenue comes from order totals (so discounts are included); cost comes from item cost snapshots.

### Top sellers and stock by category
```python
SalesItem.objects.filter(order__status="completed").values("product__name")
    .annotate(units=Sum("quantity")).order_by("-units")[:5]
Stock.objects.values(category=F("product__category__name")).annotate(units=Sum("quantity"))
```

### Warranty status without Python loops
```python
queryset.filter(is_void=False, expires_on__gte=today, expires_on__lte=today + timedelta(days=30))   # expiring soon
queryset.filter(is_void=False, expires_on__lt=today)                                                  # expired
```
`expires_on` is stored (computed on save with month-end clamping, e.g. 31 Jan + 1 month = 28 Feb), so status filters are index-friendly.

### Category subtree filter
`Category.descendant_ids()` walks children level by level and the list view filters `category_id__in=...`, so choosing "Laptops"
also lists "Gaming Laptops". Circular parents are rejected in `Category.clean()` and by a `CHECK (parent <> id)`.

### Avoiding N+1
List views use `select_related("category")` / `("customer", "warehouse")` for foreign keys and `prefetch_related("items__product")`
in the API for reverse relations.
