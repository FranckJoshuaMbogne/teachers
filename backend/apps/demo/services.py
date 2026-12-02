"""Activer / désactiver le mode démo de façon réversible."""
from contextlib import contextmanager

from django.apps import apps as django_apps
from django.contrib.contenttypes.models import ContentType
from django.db import models, transaction
from django.db.models.deletion import ProtectedError, RestrictedError
from django.db.models.signals import post_save
from django.utils import timezone

from .models import DemoRecord, DemoState


class DemoError(Exception):
    pass


@contextmanager
def recording():
    """Enregistre tout objet créé pendant le bloc (sauf le registre lui-même)."""
    records: list[tuple[type, object]] = []

    def receiver(sender, instance, created=False, raw=False, **kwargs):
        if created and not raw and sender not in (DemoRecord, DemoState):
            records.append((sender, instance.pk))

    post_save.connect(receiver, weak=False, dispatch_uid="demo-recorder")
    try:
        yield records
    finally:
        post_save.disconnect(dispatch_uid="demo-recorder")


def is_enabled() -> bool:
    return DemoState.load().enabled


def enable(*, actor, seed: int = 2026) -> dict:
    from django.core.management import call_command

    from apps.referential.models import Subject

    from .generator import Generator

    state = DemoState.load()
    if state.enabled:
        raise DemoError("Le mode démo est déjà actif.")
    # Données de référence (réelles, conservées au retour en réel) : hors enregistrement.
    if not Subject.objects.exists():
        call_command("seed_referential", verbosity=0)
    for cmd in ("seed_catalog", "seed_knowledge"):
        call_command(cmd, verbosity=0)
    with transaction.atomic():
        with recording() as created:
            summary = Generator(actor, seed).run()
        cts = {}
        DemoRecord.objects.bulk_create([
            DemoRecord(content_type=cts.setdefault(m, ContentType.objects.get_for_model(m, for_concrete_model=False)),
                       object_id=str(pk)) for m, pk in created])
        summary["objects"] = len(created)
        state.enabled, state.enabled_at, state.seed, state.summary = True, timezone.now(), seed, summary
        state.save()
    return summary


def _files_of(obj) -> list:
    return [getattr(obj, f.name) for f in obj._meta.fields if isinstance(f, models.FileField) and getattr(obj, f.name)]


def _delete(model, pk, depth=0) -> int:
    obj = model._base_manager.filter(pk=pk).first()
    if obj is None:
        return 0
    files = _files_of(obj)
    try:
        model._base_manager.filter(pk=pk).delete()  # QuerySet.delete : pas de garde « écriture seule »
    except (ProtectedError, RestrictedError) as exc:
        # Objets réels créés depuis à partir de données de démo (ex. paiement validé pendant la démo) : supprimés aussi.
        if depth > 5:
            raise
        n = 0
        for blocker in getattr(exc, "protected_objects", None) or getattr(exc, "restricted_objects", []):
            n += _delete(type(blocker), blocker.pk, depth + 1)
        return n + _delete(model, pk, depth + 1)
    for f in files:
        try:
            f.storage.delete(f.name)
        except Exception:  # fichier déjà absent
            pass
    return 1


def disable() -> int:
    state = DemoState.load()
    if not state.enabled:
        raise DemoError("Le mode démo n'est pas actif.")
    n = 0
    with transaction.atomic():
        for rec in DemoRecord.objects.select_related("content_type").order_by("-pk").iterator():
            model = rec.content_type.model_class()
            if model is not None:
                n += _delete(model, rec.object_id)
        DemoRecord.objects.all().delete()
        state.enabled, state.summary = False, {}
        state.save()
    return n
