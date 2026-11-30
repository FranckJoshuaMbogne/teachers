from .models import FeatureFlag


def is_enabled(key: str) -> bool:
    return FeatureFlag.objects.filter(key=key, enabled=True).exists()
