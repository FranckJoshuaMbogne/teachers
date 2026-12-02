from django import template

register = template.Library()


@register.simple_tag
def demo_enabled() -> bool:
    from apps.demo.models import DemoState

    try:
        return DemoState.load().enabled
    except Exception:  # base pas encore migrée
        return False
