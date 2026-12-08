from .models import ShopSettings


def shop_settings(request):
    if request.user.is_authenticated:
        return {"shop": ShopSettings.load()}
    return {}
