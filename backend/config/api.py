"""API v1 : chaque module expose son routeur, assemblé ici."""
from ninja import NinjaAPI

from apps.accounts.api import router as auth_router
from apps.accounts.services import AuthError
from apps.assessments.api import router as assessments_router
from apps.assistant.api import router as assistant_router
from apps.assistant.services import AssistantError
from apps.contests.api import router as contests_router
from apps.contests.services import ContestError
from apps.assessments.services import AssessmentError
from apps.billing.api import router as billing_router
from apps.campus.api import router as campus_router
from apps.campus.services import CampusError
from apps.billing.services import BillingError
from apps.catalog.api import router as catalog_router
from apps.chat.api import router as chat_router
from apps.chat.services import ChatError
from apps.core.api import router as core_router
from apps.diagnostics.api import router as diagnostics_router
from apps.diagnostics.services import DiagnosticError
from apps.documents.api import router as documents_router
from apps.documents.services import DocumentError
from apps.matching.services import MatchingError
from apps.notifications.api import router as notifications_router
from apps.scheduling.api import router as scheduling_router
from apps.scheduling.services import SchedulingError
from apps.tracking.api import router as tracking_router
from apps.tracking.services import TrackingError
from apps.matching.api import router as tutor_router
from apps.profiles.api import router as parent_router
from apps.profiles.api_learner import router as learner_router
from apps.profiles.services import ProfileError
from apps.progress.api import router as progress_router
from apps.recruitment.api import router as recruitment_router
from apps.recruitment.services import RecruitmentError
from apps.staffing.api import router as staffing_router
from apps.staffing.services import StaffingError
from apps.tutoring_ai.api import router as tutoring_ai_router
from apps.tutoring_ai.services import TutoringAIError
from apps.reviews.api import router as reviews_router
from apps.reviews.services import ReviewError
from apps.referential.api import router as referential_router

api = NinjaAPI(title="Teachers API", version="1", urls_namespace="api-v1")

api.add_router("/auth", auth_router)
api.add_router("/core", core_router)
api.add_router("/referential", referential_router)
api.add_router("/parent", parent_router)
api.add_router("/learner", learner_router)
api.add_router("/tutor", tutor_router)
api.add_router("/recruitment", recruitment_router)
api.add_router("/catalog", catalog_router)
api.add_router("/diagnostics", diagnostics_router)
api.add_router("/notifications", notifications_router)
api.add_router("/scheduling", scheduling_router)
api.add_router("/tracking", tracking_router)
api.add_router("/billing", billing_router)
api.add_router("/chat", chat_router)
api.add_router("/documents", documents_router)
api.add_router("/assessments", assessments_router)
api.add_router("/reviews", reviews_router)
api.add_router("/progress", progress_router)
api.add_router("/contests", contests_router)
api.add_router("/assistant", assistant_router)
api.add_router("/campus", campus_router)
api.add_router("/tutoring-ai", tutoring_ai_router)
api.add_router("/staffing", staffing_router)



def _business_error(request, exc):
    """Erreur métier → 400 avec un message lisible par l'utilisateur."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


api.add_exception_handler(AuthError, _business_error)
api.add_exception_handler(ProfileError, _business_error)
api.add_exception_handler(RecruitmentError, _business_error)
api.add_exception_handler(DiagnosticError, _business_error)
api.add_exception_handler(MatchingError, _business_error)
api.add_exception_handler(SchedulingError, _business_error)
api.add_exception_handler(TrackingError, _business_error)
api.add_exception_handler(BillingError, _business_error)
api.add_exception_handler(ChatError, _business_error)
api.add_exception_handler(DocumentError, _business_error)
api.add_exception_handler(AssessmentError, _business_error)
api.add_exception_handler(ReviewError, _business_error)
api.add_exception_handler(ContestError, _business_error)
api.add_exception_handler(AssistantError, _business_error)
api.add_exception_handler(CampusError, _business_error)
api.add_exception_handler(TutoringAIError, _business_error)
api.add_exception_handler(StaffingError, _business_error)
