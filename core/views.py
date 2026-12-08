from django.contrib import messages
from django.contrib.auth.mixins import PermissionRequiredMixin
from django.db.models import ProtectedError, Q
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .exceptions import DomainError
from .forms import BootstrapModelForm
from .models import ShopSettings


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


class PermMixin(PermissionRequiredMixin):
    """Server-side permission check on every view.

    Anonymous users are redirected to the login page; authenticated users
    without the permission get HTTP 403 (this is Django's default behaviour).
    The sidebar hides links too, but that is only cosmetic.
    """


class SearchListView(PermMixin, ListView):
    """List view with ?q= search, ?sort= ordering and pagination."""

    paginate_by = 15
    search_fields = ()
    sort_fields = {}  # {"param": "orm_field"}

    def base_queryset(self):
        """Subclasses override this to add select_related/annotate()."""
        return super().get_queryset()

    def get_queryset(self):
        qs = self.base_queryset()
        term = self.request.GET.get("q", "").strip()
        if term and self.search_fields:
            query = Q()
            for field in self.search_fields:
                query |= Q(**{f"{field}__icontains": term})
            qs = qs.filter(query)
        sort = self.request.GET.get("sort", "")
        key = sort.lstrip("-")
        if key in self.sort_fields:
            qs = qs.order_by(("-" if sort.startswith("-") else "") + self.sort_fields[key])
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "")
        ctx["sort"] = self.request.GET.get("sort", "")
        return ctx


class TitledFormMixin:
    template_name = "form.html"
    title = ""
    success_message = ""
    cancel_url = None

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["title"] = self.title
        ctx["cancel_url"] = self.cancel_url
        return ctx

    def form_valid(self, form):
        response = super().form_valid(form)
        if self.success_message:
            messages.success(self.request, self.success_message)
        return response


class CreateRecordView(PermMixin, TitledFormMixin, CreateView):
    pass


class UpdateRecordView(PermMixin, TitledFormMixin, UpdateView):
    pass


class ProtectedDeleteView(PermMixin, DeleteView):
    """Delete with confirmation; shows a friendly message instead of a 500
    when related records (e.g. stock history) protect the row."""

    template_name = "confirm_delete.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["cancel_url"] = self.get_success_url()
        return ctx

    def form_valid(self, form):
        try:
            response = super().form_valid(form)
        except ProtectedError:
            messages.error(
                self.request,
                "This record is referenced by other data (orders, stock history, ...) "
                "and cannot be deleted. Mark it inactive instead.",
            )
            return HttpResponseRedirect(self.get_success_url())
        messages.success(self.request, "Deleted successfully.")
        return response


class DomainActionMixin:
    """Helper for POST-only action views (receive, cancel, ...)."""

    def run_action(self, request, func, success_message):
        try:
            func()
        except DomainError as exc:
            messages.error(request, str(exc))
            return False
        messages.success(request, success_message)
        return True


class ShopSettingsForm(BootstrapModelForm):
    class Meta:
        model = ShopSettings
        fields = ["shop_name", "address", "phone", "email", "invoice_footer"]


class ShopSettingsView(PermMixin, TitledFormMixin, UpdateView):
    permission_required = "core.change_shopsettings"
    form_class = ShopSettingsForm
    title = "Shop settings"
    success_message = "Settings saved."

    def get_object(self, queryset=None):
        return ShopSettings.load()

    def get_success_url(self):
        from django.urls import reverse

        return reverse("core:shop_settings")


class OrderEditView(PermMixin, View):
    """Shared create/edit flow for orders made of a header form + line formset.

    Purchases and sales both inherit from this class (inheritance used to share
    a real workflow). Subclasses only say how to build the forms and which
    service call saves the order.
    """

    template_name = "orders/order_form.html"
    form_class = None
    formset_class = None
    title = ""
    cancel_url = None
    object = None

    def get_object(self):
        return None

    def get_initial(self):
        return {}

    def get_line_initial(self):
        return []

    def save(self, request, form, lines):  # pragma: no cover - abstract
        raise NotImplementedError

    def redirect_to(self, order):  # pragma: no cover - abstract
        raise NotImplementedError

    def render_forms(self, request, form, formset):
        return render(request, self.template_name, {
            "form": form, "formset": formset, "title": self.title,
            "order": self.object, "cancel_url": self.cancel_url,
            "price_label": formset.empty_form.fields["unit_price"].label,
        })

    def load_object(self, kwargs):
        """Runs after the permission check (inside get/post), so unauthorised
        users never learn whether an order exists."""
        self.object = self.get_object() if "pk" in kwargs else None
        if self.object is not None and not getattr(self.object, "is_editable", True):
            messages.error(self.request, f"{self.object.number} can no longer be edited.")
            return self.redirect_to(self.object)
        return None

    def get(self, request, *args, **kwargs):
        blocked = self.load_object(kwargs)
        if blocked:
            return blocked
        return self.render_forms(
            request,
            self.form_class(initial=self.get_initial()),
            self.formset_class(initial=self.get_line_initial(), prefix="lines"),
        )

    def post(self, request, *args, **kwargs):
        from .forms import order_lines_from_formset

        blocked = self.load_object(kwargs)
        if blocked:
            return blocked
        form = self.form_class(request.POST)
        formset = self.formset_class(request.POST, prefix="lines")
        if form.is_valid() and formset.is_valid():
            try:
                order = self.save(request, form, order_lines_from_formset(formset))
            except DomainError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, f"{order.number} saved.")
                return self.redirect_to(order)
        return self.render_forms(request, form, formset)
