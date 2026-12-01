from unittest import mock

import pytest

from apps.ai import gateway


class Resp:
    def __init__(self, status, payload=None):
        self.status_code, self._p, self.text = status, payload or {}, "erreur"

    def json(self):
        return self._p


@pytest.mark.django_db
def test_groq_call_shape_and_errors(settings):
    settings.AI_PROVIDER, settings.AI_API_KEY, settings.AI_MODEL = "groq", "gsk_test", "llama-3.3-70b-versatile"
    ok = Resp(200, {"choices": [{"message": {"content": "Salut [PERSONNE_1] !"}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 4}})
    with mock.patch("requests.post", return_value=ok) as post:
        r = gateway.complete(user=None, feature_code="direction", system="Aide.<fallback>x</fallback>",
                             messages=[{"role": "user", "content": "Je suis Paul"}], names=["Paul"])
    url, kw = post.call_args.args[0], post.call_args.kwargs
    assert url == "https://api.groq.com/openai/v1/chat/completions"
    assert kw["headers"]["Authorization"] == "Bearer gsk_test"
    assert kw["json"]["messages"][0] == {"role": "system", "content": "Aide."}  # repli retiré
    assert "Paul" not in kw["json"]["messages"][1]["content"]                  # nom masqué avant envoi
    assert r.text == "Salut Paul !" and r.input_tokens == 12
    with mock.patch("requests.post", return_value=Resp(429)), pytest.raises(gateway.AIUnavailable, match="gratuite"):
        gateway.complete(user=None, feature_code="direction", system="x", messages=[{"role": "user", "content": "y"}])
    settings.AI_API_KEY = ""
    with pytest.raises(gateway.AIUnavailable, match="Clé"):
        gateway.complete(user=None, feature_code="direction", system="x", messages=[{"role": "user", "content": "y"}])


@pytest.mark.django_db
def test_reasoning_model_gets_budget_and_empty_answer_is_an_error(settings):
    settings.AI_PROVIDER, settings.AI_API_KEY, settings.AI_MODEL = "groq", "gsk_test", "openai/gpt-oss-120b"
    empty = Resp(200, {"choices": [{"message": {"content": ""}, "finish_reason": "length"}], "usage": {}})
    with mock.patch("requests.post", return_value=empty) as post, pytest.raises(gateway.AIUnavailable):
        gateway.complete(user=None, feature_code="direction", system="x", messages=[{"role": "user", "content": "y"}],
                         max_tokens=40)
    body = post.call_args.kwargs["json"]
    assert body["max_tokens"] == 1064 and body["reasoning_effort"] == "low" and body["include_reasoning"] is False
