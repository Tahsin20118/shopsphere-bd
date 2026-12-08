from datetime import date

import pytest
from django.db import IntegrityError

from core.exceptions import DomainError, InvalidStateError
from repairs.models import ServiceRequest
from repairs.services import RepairService
from warranty.models import Warranty, add_months
from warranty.services import WarrantyService

pytestmark = pytest.mark.django_db
W = Warranty.Status


def test_add_months_clamps_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2026, 11, 15), 3) == date(2027, 2, 15)
    assert add_months(date(2026, 6, 15), 24) == date(2028, 6, 15)


def test_expiry_date_and_status_transitions(product, customer):
    w = WarrantyService.register(product=product, customer=customer, serial_number=" sn-001 ",
                                 purchase_date=date(2026, 1, 15), duration_months=6)
    assert w.serial_number == "SN-001" and w.expires_on == date(2026, 7, 15)
    assert w.status_on(date(2026, 3, 1)) == W.ACTIVE
    assert w.status_on(date(2026, 6, 15)) == W.EXPIRING       # exactly 30 days left
    assert w.status_on(date(2026, 6, 14)) == W.ACTIVE         # 31 days left
    assert w.status_on(date(2026, 7, 15)) == W.EXPIRING       # last valid day
    assert w.status_on(date(2026, 7, 16)) == W.EXPIRED
    w.is_void = True
    assert w.status_on(date(2026, 3, 1)) == W.VOID


def test_expiring_soon_and_status_filter(product, customer):
    for serial, start in [("A", date(2026, 1, 1)), ("B", date(2025, 1, 1)), ("C", date(2026, 6, 1))]:
        WarrantyService.register(product=product, serial_number=serial, purchase_date=start, duration_months=12)
    today = date(2026, 6, 15)
    # A ends 2027-01-01 (active), B ended 2026-01-01 (expired), C ends 2027-06-01 (active)
    assert list(WarrantyService.expiring_soon(today=today)) == []
    WarrantyService.register(product=product, serial_number="D", purchase_date=date(2025, 7, 1), duration_months=12)  # ends 2026-07-01
    assert [w.serial_number for w in WarrantyService.expiring_soon(today=today)] == ["D"]
    base = Warranty.objects.all()
    assert {w.serial_number for w in WarrantyService.filter_by_status(base, W.EXPIRED, today)} == {"B"}
    assert {w.serial_number for w in WarrantyService.filter_by_status(base, W.ACTIVE, today)} == {"A", "C"}


def test_serial_unique_per_product_and_lookup(product, product2):
    WarrantyService.register(product=product, serial_number="X1", purchase_date=date(2026, 1, 1))
    WarrantyService.register(product=product2, serial_number="X1", purchase_date=date(2026, 1, 1))  # other product: ok
    with pytest.raises(IntegrityError):
        WarrantyService.register(product=product, serial_number="x1", purchase_date=date(2026, 1, 1))


def test_lookup_is_case_insensitive(product):
    WarrantyService.register(product=product, serial_number="abc123", purchase_date=date(2026, 1, 1))
    assert WarrantyService.lookup("ABC123").count() == 1
    assert WarrantyService.lookup(" abc123 ").count() == 1


# ------------------------------------------------------------- repairs
def test_repair_workflow_and_history(customer, product, technician=None):
    r = RepairService.create_request(customer=customer, product=product, serial_number="S1",
                                     problem_description="No display", estimated_cost=3000)
    assert r.number == f"SR-{r.pk:06d}" and r.status == "received" and r.logs.count() == 1
    S = ServiceRequest.Status
    RepairService.change_status(r, S.DIAGNOSING)
    RepairService.change_status(r, S.WAITING_PARTS, note="panel ordered")
    RepairService.change_status(r, S.IN_PROGRESS)
    with pytest.raises(DomainError):
        RepairService.change_status(r, S.COMPLETED)           # final cost missing
    RepairService.change_status(r, S.COMPLETED, final_cost=3500)
    RepairService.change_status(r, S.DELIVERED)
    r.refresh_from_db()
    assert r.final_cost == 3500 and r.completed_at and r.delivered_at and not r.is_open
    assert [log.to_status for log in r.logs.all()] == ["received", "diagnosing", "waiting_parts", "in_progress", "completed", "delivered"]


def test_invalid_repair_transition(customer):
    r = RepairService.create_request(customer=customer, device_name="Old laptop", problem_description="x")
    with pytest.raises(InvalidStateError):
        RepairService.change_status(r, ServiceRequest.Status.DELIVERED)


def test_repair_needs_a_device(customer):
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        RepairService.create_request(customer=customer, problem_description="x")
