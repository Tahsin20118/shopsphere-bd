from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, UserCreationForm

from core.forms import BootstrapFormMixin, BootstrapModelForm

from .models import User


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    pass


class StyledPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class UserCreateForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "role")


class UserUpdateForm(BootstrapModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "role", "is_active")

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Prevent an administrator from locking themselves out.
        if acting_user is not None and self.instance.pk == acting_user.pk:
            self.fields["role"].disabled = True
            self.fields["is_active"].disabled = True


class ProfileForm(BootstrapModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone")
