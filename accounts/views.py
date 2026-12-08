from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.urls import reverse_lazy
from django.views.generic import CreateView, TemplateView, UpdateView

from core.views import PermMixin, SearchListView, TitledFormMixin, UpdateRecordView

from .forms import LoginForm, ProfileForm, StyledPasswordChangeForm, UserCreateForm, UserUpdateForm
from .models import User


class AppLoginView(LoginView):
    template_name = "login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class AppLogoutView(LogoutView):
    """POST-only logout (Django 5+)."""


class PasswordChange(LoginRequiredMixin, TitledFormMixin, PasswordChangeView):
    form_class = StyledPasswordChangeForm
    title = "Change password"
    success_url = reverse_lazy("accounts:profile")
    success_message = "Your password was changed."


class ProfileView(LoginRequiredMixin, TemplateView):
    template_name = "accounts/profile.html"


class ProfileEditView(LoginRequiredMixin, TitledFormMixin, UpdateView):
    form_class = ProfileForm
    title = "Edit profile"
    success_url = reverse_lazy("accounts:profile")
    success_message = "Profile updated."

    def get_object(self, queryset=None):
        return self.request.user


class UserListView(SearchListView):
    permission_required = "accounts.view_user"
    model = User
    template_name = "accounts/user_list.html"
    search_fields = ("username", "first_name", "last_name", "email")
    sort_fields = {"username": "username", "role": "role"}


class UserCreateView(PermMixin, TitledFormMixin, CreateView):
    """Accounts are created by administrators only. Open self-registration
    would let anyone on the network create a login to a business system."""

    permission_required = "accounts.add_user"
    form_class = UserCreateForm
    title = "Add user"
    success_url = reverse_lazy("accounts:user_list")
    success_message = "User created."
    cancel_url = reverse_lazy("accounts:user_list")


class UserUpdateView(UpdateRecordView):
    permission_required = "accounts.change_user"
    model = User
    form_class = UserUpdateForm
    title = "Edit user"
    success_url = reverse_lazy("accounts:user_list")
    success_message = "User updated."
    cancel_url = reverse_lazy("accounts:user_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["acting_user"] = self.request.user
        return kwargs
