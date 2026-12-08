from django.apps import apps
from django.contrib.auth.management import create_permissions
from django.db.models.signals import post_migrate
from django.dispatch import receiver


@receiver(post_migrate)
def create_role_groups(sender, using="default", **kwargs):
    """After migrations, (re)build the role groups.

    post_migrate fires once per app. Permissions of an app only exist after its
    own signal has run, so we do the work only for the *last* app with models,
    and explicitly make sure all permissions exist first.
    """
    configs = [c for c in apps.get_app_configs() if c.models_module]
    if sender is not configs[-1]:
        return
    for config in configs:
        create_permissions(config, verbosity=0, using=using)
    from .roles import setup_roles

    setup_roles()
