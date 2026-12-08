from django.db import models

from core.models import TimeStampedModel


class Customer(TimeStampedModel):
    """A named customer. Walk-in (guest) buyers are modelled as a sales order
    with ``customer = NULL`` - no placeholder customer row is needed."""

    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
