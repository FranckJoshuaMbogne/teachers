from ninja import Router, Schema

from .models import SiteSetting

router = Router(tags=["core"])


class ServiceInfoOut(Schema):
    service_name: str
    service_phone: str


@router.get("/service", response=ServiceInfoOut, auth=None)
def service_info(request):
    """Numéro du service à appeler en cas d'urgence (affiché aux parents et élèves)."""
    s = SiteSetting.load()
    return {"service_name": s.service_name, "service_phone": s.service_phone}
