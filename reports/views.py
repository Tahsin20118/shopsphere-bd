from decimal import Decimal

from django.utils import timezone
from django.views.generic import TemplateView

from core.csv_utils import csv_response
from core.views import PermMixin

from .forms import DateRangeForm, MonthForm, SingleDateForm
from .services import ReportService


class DashboardView(PermMixin, TemplateView):
    permission_required = "reports.view_dashboard"
    template_name = "reports/dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(ReportService.dashboard())
        return ctx


class ReportView(PermMixin, TemplateView):
    """Base for report pages: optional date filtering and ?export=csv."""

    csv_name = "report"

    def date_range(self):
        today = timezone.localdate()
        form = DateRangeForm(self.request.GET or None)
        start, end = today.replace(day=1), today
        if form.is_valid():
            start = form.cleaned_data["start"] or start
            end = form.cleaned_data["end"] or end
        elif self.request.GET:
            form = DateRangeForm(None)  # invalid filter -> fall back to defaults
        form.initial = {"start": start, "end": end}
        return form, start, end

    def get(self, request, *args, **kwargs):
        ctx = self.get_context_data(**kwargs)
        if request.GET.get("export") == "csv":
            header, rows = self.csv_rows(ctx)
            return csv_response(f"{self.csv_name}.csv", header, rows)
        return self.render_to_response(ctx)

    def csv_rows(self, ctx):  # pragma: no cover - overridden
        raise NotImplementedError


class DailySalesView(ReportView):
    permission_required = "reports.view_sales_reports"
    template_name = "reports/daily_sales.html"
    csv_name = "daily-sales"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form = SingleDateForm(self.request.GET or None)
        day = (form.cleaned_data.get("date") if form.is_valid() else None) or timezone.localdate()
        form.initial = {"date": day}
        ctx.update(form=form, day=day, summary=ReportService.sales_summary(day, day),
                   orders=ReportService.sales_list(day, day))
        return ctx

    def csv_rows(self, ctx):
        rows = [(o.number, timezone.localtime(o.completed_at).strftime("%H:%M"), o.customer_name,
                 o.get_payment_method_display(), o.subtotal, o.discount_amount, o.total_amount)
                for o in ctx["orders"]]
        return ["Order", "Time", "Customer", "Payment", "Subtotal", "Discount", "Total"], rows


class MonthlySalesView(ReportView):
    permission_required = "reports.view_sales_reports"
    template_name = "reports/monthly_sales.html"
    csv_name = "monthly-sales"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        today = timezone.localdate()
        form = MonthForm(self.request.GET) if self.request.GET else MonthForm()
        year, month = today.year, today.month
        if form.is_valid():
            year, month = form.cleaned_data["year"], form.cleaned_data["month"]
        form.initial = {"year": year, "month": month}
        ctx.update(form=form, year=year, month=month, **ReportService.monthly_sales(year, month))
        return ctx

    def csv_rows(self, ctx):
        return ["Date", "Orders", "Revenue"], [(d["day"], d["orders"], d["revenue"]) for d in ctx["by_day"]]


class PurchaseReportView(ReportView):
    permission_required = "reports.view_sales_reports"
    template_name = "reports/purchase_report.html"
    csv_name = "purchases"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form, start, end = self.date_range()
        ctx.update(form=form, start=start, end=end, summary=ReportService.purchase_summary(start, end),
                   orders=ReportService.purchases(start, end))
        return ctx

    def csv_rows(self, ctx):
        return (["Order", "Date", "Supplier", "Warehouse", "Status", "Total"],
                [(o.number, o.order_date, o.supplier.company_name, o.warehouse.name, o.get_status_display(), o.total)
                 for o in ctx["orders"]])


class InventoryReportView(ReportView):
    permission_required = "reports.view_inventory_reports"
    template_name = "reports/inventory_report.html"
    csv_name = "inventory"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        rows = list(ReportService.inventory_rows())
        ctx.update(rows=rows, total_cost=sum((r.cost_value for r in rows), Decimal("0")),
                   total_retail=sum((r.retail_value for r in rows), Decimal("0")),
                   total_units=sum(r.total_stock for r in rows))
        return ctx

    def csv_rows(self, ctx):
        return (["SKU", "Product", "Category", "Units", "Cost value", "Retail value"],
                [(r.sku, r.name, r.category.name, r.total_stock, r.cost_value, r.retail_value) for r in ctx["rows"]])


class LowStockReportView(ReportView):
    permission_required = "reports.view_inventory_reports"
    template_name = "reports/low_stock_report.html"
    csv_name = "low-stock"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["products"] = list(ReportService.low_stock())
        return ctx

    def csv_rows(self, ctx):
        return (["SKU", "Product", "Category", "In stock", "Minimum"],
                [(p.sku, p.name, p.category.name, p.total_stock, p.min_stock_level) for p in ctx["products"]])


class ProfitReportView(ReportView):
    permission_required = "reports.view_profit_report"
    template_name = "reports/profit_report.html"
    csv_name = "profit-estimate"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        form, start, end = self.date_range()
        ctx.update(form=form, start=start, end=end, report=ReportService.profit_report(start, end))
        return ctx

    def csv_rows(self, ctx):
        return (["SKU", "Product", "Units", "Sales (before order discounts)", "Estimated cost", "Estimated gross profit"],
                [(r["product__sku"], r["product__name"], r["units"], r["sales"], r["cost"], r["profit"])
                 for r in ctx["report"]["by_product"]])
