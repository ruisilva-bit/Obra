from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import ChangeEvent, Comment, Contractor


class Conflict(Exception):
    def __init__(self, current):
        self.current = current


@transaction.atomic
def update_contractor(pk, version, values):
    current = get_object_or_404(Contractor, pk=pk)
    if current.version != version:
        raise Conflict(current)
    changes = {
        field: value
        for field, value in values.items()
        if getattr(current, field) != value
    }
    if not changes:
        return version
    updated = Contractor.objects.filter(pk=pk, version=version).update(
        **changes, version=version + 1, updated_at=timezone.now()
    )
    if not updated:
        raise Conflict(Contractor.objects.get(pk=pk))
    for field, kind in (("status", "status"), ("price_cents", "price")):
        if field in changes:
            ChangeEvent.objects.create(
                contractor=current,
                kind=kind,
                previous=getattr(current, field),
                current=changes[field],
            )
    return version + 1


@transaction.atomic
def append_comment(pk, text):
    contractor = get_object_or_404(Contractor, pk=pk)
    Comment.objects.create(contractor=contractor, text=text)
