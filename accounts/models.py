from django.contrib.auth.models import AbstractUser, Group
from django.db import models


class User(AbstractUser):
    """Custom user with a business role.

    The ``role`` field is the single source of truth. On every save the user is
    placed in the matching Django Group, and that Group carries the Django
    permissions enforced by the views and the API (see accounts/roles.py).
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        MANAGER = "manager", "Manager"
        SALES = "sales", "Sales Staff"
        INVENTORY = "inventory", "Inventory Staff"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SALES)
    phone = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["username"]

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        if self.role == self.Role.ADMIN:
            self.is_staff = True  # may open /admin/
        super().save(*args, **kwargs)
        self.sync_group()

    def sync_group(self):
        group = Group.objects.filter(name=self.get_role_display()).first()
        if group is not None:
            self.groups.set([group])

    @property
    def display_name(self):
        return self.get_full_name() or self.username
