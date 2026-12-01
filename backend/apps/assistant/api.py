from ninja import Router, Schema

from apps.accounts.auth import tutor_only

from . import services
from .models import AssistantMessage

router = Router(tags=["assistant"])


class AskIn(Schema):
    question: str
    via_voice: bool = False


class MessageOut(Schema):
    id: int
    role: str
    body: str
    escalated: bool
    sources: list[str]
    created_at: str


def _out(m: AssistantMessage) -> dict:
    return {"id": m.pk, "role": m.role, "body": m.body, "escalated": m.escalated, "sources": m.sources,
            "created_at": m.created_at.isoformat()}


@router.get("/direction", response=list[MessageOut], auth=tutor_only)
def history(request):
    msgs = AssistantMessage.objects.filter(user=request.user).order_by("-created_at")[:40]
    return [_out(m) for m in reversed(list(msgs))]


@router.post("/direction", response=MessageOut, auth=tutor_only)
def ask(request, data: AskIn):
    return _out(services.ask(request.user, data.question, via_voice=data.via_voice))
