from django.db import transaction
from django.utils import timezone

from core.exceptions import DomainError, InvalidStateError

from .models import ServiceLog, ServiceRequest

S = ServiceRequest.Status

# Allowed status transitions (a simple state machine).
TRANSITIONS = {
    S.RECEIVED: {S.DIAGNOSING},
    S.DIAGNOSING: {S.IN_PROGRESS, S.WAITING_PARTS, S.COMPLETED},
    S.IN_PROGRESS: {S.WAITING_PARTS, S.COMPLETED},
    S.WAITING_PARTS: {S.IN_PROGRESS, S.COMPLETED},
    S.COMPLETED: {S.DELIVERED},
    S.DELIVERED: set(),
}


class RepairService:
    @staticmethod
    @transaction.atomic
    def create_request(*, user=None, **fields):
        request = ServiceRequest(created_by=user, **fields)
        request.full_clean(exclude=["number"])
        request.save()
        ServiceLog.objects.create(
            request=request, from_status="", to_status=S.RECEIVED, note="Device received", changed_by=user
        )
        return request

    @staticmethod
    def allowed_next(request):
        return [s for s in S if s in TRANSITIONS[request.status]]

    @staticmethod
    @transaction.atomic
    def change_status(request, new_status, *, user=None, note="", final_cost=None):
        request = ServiceRequest.objects.select_for_update().get(pk=request.pk)
        if new_status not in TRANSITIONS[request.status]:
            raise InvalidStateError(
                f"Cannot move a request from '{request.get_status_display()}' to '{S(new_status).label}'."
            )
        if new_status == S.COMPLETED:
            if final_cost is None:
                raise DomainError("Enter the final cost when completing a repair.")
            request.final_cost = final_cost
            request.completed_at = timezone.now()
        if new_status == S.DELIVERED:
            request.delivered_at = timezone.now()
        previous = request.status
        request.status = new_status
        request.save()
        ServiceLog.objects.create(
            request=request, from_status=previous, to_status=new_status, note=note, changed_by=user
        )
        return request
