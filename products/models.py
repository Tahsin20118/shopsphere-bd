from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from core.models import IMAGE_VALIDATORS, TimeStampedModel


class Category(TimeStampedModel):
    """Product category. Categories form a tree through ``parent``."""

    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    parent = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="children"
    )

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["name"]
        constraints = [
            # A NULL parent is "distinct" for UNIQUE in PostgreSQL, so root
            # categories need their own partial unique index.
            models.UniqueConstraint(
                fields=["parent", "name"], name="uniq_category_name_per_parent"
            ),
            models.UniqueConstraint(
                fields=["name"], condition=Q(parent__isnull=True),
                name="uniq_root_category_name",
            ),
            models.CheckConstraint(
                condition=~Q(parent=F("id")), name="category_not_its_own_parent"
            ),
        ]

    def __str__(self):
        return self.full_path

    @property
    def full_path(self):
        names, node, guard = [self.name], self.parent, 0
        while node is not None and guard < 20:
            names.insert(0, node.name)
            node, guard = node.parent, guard + 1
        return " › ".join(names)

    def clean(self):
        """Reject circular hierarchies (A -> B -> A, or A -> A)."""
        if self.parent_id is None or self.pk is None:
            return
        node, seen = self.parent, set()
        while node is not None and node.pk not in seen:
            if node.pk == self.pk:
                raise ValidationError(
                    {"parent": "A category cannot be moved under itself or one of its sub-categories."}
                )
            seen.add(node.pk)
            node = node.parent

    def save(self, *args, **kwargs):
        self.clean()  # enforce the invariant for forms, API and shell alike
        super().save(*args, **kwargs)

    def descendant_ids(self):
        """This category's id plus the ids of all nested sub-categories."""
        ids, frontier = {self.pk}, [self.pk]
        while frontier:
            frontier = list(
                Category.objects.filter(parent_id__in=frontier).values_list("pk", flat=True)
            )
            frontier = [pk for pk in frontier if pk not in ids]
            ids.update(frontier)
        return ids


class Product(TimeStampedModel):
    name = models.CharField(max_length=200)
    sku = models.CharField("SKU", max_length=50, unique=True)
    barcode = models.CharField(max_length=64, unique=True, null=True, blank=True)
    description = models.TextField(blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    brand = models.CharField(max_length=100, blank=True)
    purchase_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    image = models.ImageField(upload_to="products/", blank=True, validators=IMAGE_VALIDATORS)
    min_stock_level = models.PositiveIntegerField(default=5)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(condition=Q(purchase_price__gte=0), name="product_purchase_price_gte_0"),
            models.CheckConstraint(condition=Q(selling_price__gte=0), name="product_selling_price_gte_0"),
        ]
        indexes = [
            models.Index(fields=["name"]),
            models.Index(fields=["category", "is_active"]),
        ]

    def __str__(self):
        return f"{self.sku} - {self.name}"

    def save(self, *args, **kwargs):
        self.sku = (self.sku or "").strip().upper()
        self.barcode = (self.barcode or "").strip() or None  # keep UNIQUE usable
        super().save(*args, **kwargs)

    @property
    def margin(self):
        return self.selling_price - self.purchase_price
