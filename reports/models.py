from django.db import models


class ReportAccess(models.Model):
    """Unmanaged model (no table). It exists only to carry the custom
    permissions that guard the dashboard and report pages."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [
            ("view_dashboard", "Can view the dashboard"),
            ("view_sales_reports", "Can view sales and purchase reports"),
            ("view_inventory_reports", "Can view inventory reports"),
            ("view_profit_report", "Can view the profit estimation report"),
        ]
