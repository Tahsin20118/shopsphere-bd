from django.contrib import admin

from .models import Invoice, Payment, SalesItem, SalesOrder

admin.site.register(Payment)
admin.site.register(Invoice)


class SalesItemInline(admin.TabularInline):
    model = SalesItem
    extra = 0


@admin.register(SalesOrder)
class SalesOrderAdmin(admin.ModelAdmin):
    list_display = ("number", "customer", "status", "total_amount", "created_at")
    list_filter = ("status",)
    inlines = [SalesItemInline]
