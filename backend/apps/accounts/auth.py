"""Authentification de l'API et contrôle d'accès par rôle."""
from ninja.errors import HttpError
from ninja.security import HttpBearer

from .models import User
from .services import user_from_token


class TokenAuth(HttpBearer):
    def __init__(self, *roles: str):
        super().__init__()
        self.roles = set(roles)

    def authenticate(self, request, token):
        user = user_from_token(token)
        if user is None:
            return None
        if self.roles and user.role not in self.roles:
            raise HttpError(403, "Accès réservé à un autre type de compte.")
        request.user = user
        return user


any_user = TokenAuth()
parent_only = TokenAuth(User.Role.PARENT)
learner_only = TokenAuth(User.Role.LEARNER)
tutor_only = TokenAuth(User.Role.TUTOR)
student_only = TokenAuth(User.Role.STUDENT)
learner_or_student = TokenAuth(User.Role.LEARNER, User.Role.STUDENT)
