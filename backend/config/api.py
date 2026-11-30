"""API v1 : chaque module expose son routeur, assemblé ici."""
from ninja import NinjaAPI

from apps.accounts.api import router as auth_router
from apps.accounts.services import AuthError
from apps.core.api import router as core_router
from apps.matching.api import router as tutor_router
from apps.profiles.api import router as parent_router
from apps.profiles.api_learner import router as learner_router
from apps.profiles.services import ProfileError
from apps.referential.api import router as referential_router

api = NinjaAPI(title="Teachers API", version="1", urls_namespace="api-v1")

api.add_router("/auth", auth_router)
api.add_router("/core", core_router)
api.add_router("/referential", referential_router)
api.add_router("/parent", parent_router)
api.add_router("/learner", learner_router)
api.add_router("/tutor", tutor_router)



def _business_error(request, exc):
    """Erreur métier → 400 avec un message lisible par l'utilisateur."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


api.add_exception_handler(AuthError, _business_error)
api.add_exception_handler(ProfileError, _business_error)
