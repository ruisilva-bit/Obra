from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone

from .models import ChangeEvent, Comment, Contractor, Label


class Conflict(Exception):
    def __init__(self, current):
        self.current = current


class DuplicateLabel(Exception):
    pass


class DuplicateContractor(Exception):
    def __init__(self, matches):
        self.matches = matches


def matching_contractors(values, *, exclude=None):
    query = Q()
    for field in ("nif", "source_url"):
        if values.get(field):
            query |= Q(**{field: values[field]})
    if not query:
        return []
    return list(Contractor.objects.filter(query).exclude(pk=exclude).order_by("pk")[:5])


@transaction.atomic
def create_contractor(values):
    matches = matching_contractors(values)
    if matches:
        raise DuplicateContractor(matches)
    return Contractor.objects.create(**values)


def selected_labels(labels, new_label):
    wanted = {label.pk for label in labels}
    if new_label:
        name, color = new_label
        label, created = Label.objects.get_or_create(
            name_key=name.casefold(), defaults={"name": name, "color": color}
        )
        if not created:
            raise DuplicateLabel
        wanted.add(label.pk)
    return wanted


@transaction.atomic
def update_contractor(pk, version, values, *, labels=None, new_label=None):
    current = get_object_or_404(Contractor, pk=pk)
    if current.version != version:
        raise Conflict(current)
    changes = {
        field: value
        for field, value in values.items()
        if getattr(current, field) != value
    }
    if changes.keys() & {"nif", "source_url"}:
        matches = matching_contractors(values, exclude=pk)
        if matches:
            raise DuplicateContractor(matches)
    wanted = selected_labels(labels, new_label) if labels is not None else None
    labels_changed = wanted is not None and wanted != set(
        current.labels.values_list("pk", flat=True)
    )
    if not changes and not labels_changed:
        return version
    updated = Contractor.objects.filter(pk=pk, version=version).update(
        **changes, version=version + 1, updated_at=timezone.now()
    )
    if not updated:
        raise Conflict(Contractor.objects.get(pk=pk))
    if labels_changed:
        current.labels.set(wanted)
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
