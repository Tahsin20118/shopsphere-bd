# Contributing

Thanks for helping improve ShopSphere BD.

## Development setup
Follow the *Quick start* in [README.md](README.md). Use a throw-away PostgreSQL database for development.

## Ground rules
1. **Stock changes only through `InventoryService`.** Never write `Stock.quantity` or create `StockTransaction` rows from views, serializers or scripts.
2. **Business rules live in services** (`*/services.py`). Views and API viewsets stay thin and translate `DomainError` into messages / HTTP responses.
3. **Every permission check happens on the server.** Hiding a button is not security.
4. **Money is `Decimal`**, never `float`.
5. Add or update tests with every behaviour change. Bug fixes need a regression test.

## Before opening a pull request
```bash
ruff check .                      # lint
python manage.py makemigrations --check --dry-run   # no missing migrations
pytest                            # whole suite must pass
```
Keep commits focused, describe *why* in the message, and update `CHANGELOG.md`.

## Reporting security issues
Please do not open a public issue for vulnerabilities. Contact the maintainers privately.
