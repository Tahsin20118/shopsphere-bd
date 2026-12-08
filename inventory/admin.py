from django.contrib import admin

from .models import Stock, StockTransaction, Warehouse

admin.site.register(Warehouse)
admin.site.register(Stock)


@admin.register(StockTransaction)
class StockTransactionAdmin(admin.ModelAdmin):
    """Read-only: the ledger must only change through InventoryService."""

    list_display = ("created_at", "product", "warehouse", "transaction_type", "quantity_change", "quantity_after")
    list_filter = ("transaction_type", "warehouse")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
