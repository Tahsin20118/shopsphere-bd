from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import DetailView

from core.exceptions import DomainError
from core.views import CreateRecordView, PermMixin, SearchListView, UpdateRecordView

from .forms import ServiceRequestForm, ServiceStatusForm
from .models import ServiceRequest
from .services import RepairService


class RequestListView(SearchListView):
    permission_required = "repairs.view_servicerequest"
    model = ServiceRequest
    template_name = "repairs/request_list.html"
    search_fields = ("number", "customer__name", "customer__phone", "serial_number", "device_name", "product__name")
    sort_fields = {"date": "created_at", "status": "status"}

    def base_queryset(self):
        return ServiceRequest.objects.select_related("customer", "product", "technician")

    def get_queryset(self):
        qs = super().get_queryset()
        status = self.request.GET.get("status")
        if status == "open":
            qs = qs.exclude(status__in=[ServiceRequest.Status.COMPLETED, ServiceRequest.Status.DELIVERED])
        elif status in ServiceRequest.Status.values:
            qs = qs.filter(status=status)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(statuses=ServiceRequest.Status.choices, status=self.request.GET.get("status", ""))
        return ctx


class RequestDetailView(PermMixin, DetailView):
    permission_required = "repairs.view_servicerequest"
    template_name = "repairs/request_detail.html"

    def get_queryset(self):
        return ServiceRequest.objects.select_related("customer", "product", "technician", "created_by")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["logs"] = self.object.logs.select_related("changed_by")
        if self.request.user.has_perm("repairs.change_servicerequest") and RepairService.allowed_next(self.object):
            ctx["status_form"] = ServiceStatusForm(service_request=self.object)
        return ctx


class RequestCreateView(CreateRecordView):
    permission_required = "repairs.add_servicerequest"
    form_class = ServiceRequestForm
    title = "New service request"
    cancel_url = reverse_lazy("repairs:request_list")

    def form_valid(self, form):
        try:
            self.object = RepairService.create_request(user=self.request.user, **{
                f: form.cleaned_data[f] for f in form.Meta.fields
            })
        except DomainError as exc:
            form.add_error(None, str(exc))
            return self.form_invalid(form)
        messages.success(self.request, f"{self.object.number} created.")
        return redirect("repairs:request_detail", pk=self.object.pk)


class RequestUpdateView(UpdateRecordView):
    permission_required = "repairs.change_servicerequest"
    model = ServiceRequest
    form_class = ServiceRequestForm
    title = "Edit service request"
    success_message = "Service request updated."
    cancel_url = reverse_lazy("repairs:request_list")

    def get_success_url(self):
        return reverse_lazy("repairs:request_detail", args=[self.object.pk])


class RequestStatusView(PermMixin, View):
    permission_required = "repairs.change_servicerequest"
    http_method_names = ["post"]

    def post(self, request, pk):
        service_request = get_object_or_404(ServiceRequest, pk=pk)
        form = ServiceStatusForm(request.POST, service_request=service_request)
        if form.is_valid():
            d = form.cleaned_data
            try:
                RepairService.change_status(
                    service_request, d["status"], user=request.user, note=d["note"], final_cost=d["final_cost"]
                )
                messages.success(request, "Status updated.")
            except DomainError as exc:
                messages.error(request, str(exc))
        else:
            messages.error(request, "Invalid status change.")
        return redirect("repairs:request_detail", pk=pk)
