import sqlite3
from functools import wraps

from django.db import DatabaseError, OperationalError
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_vary_headers
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_http_methods,
    require_POST,
    require_safe,
)

from .forms import (
    CommentForm,
    ContractorEditForm,
    ContractorForm,
    MoveForm,
    RaciusForm,
    price_input,
)
from .models import Contractor, Status
from .racius import RaciusError, fetch_company
from .services import (
    Conflict,
    DuplicateContractor,
    DuplicateLabel,
    append_comment,
    create_contractor,
    matching_contractors,
    update_contractor,
)

CONFLICT_MESSAGE = "Outra sessão alterou este empreiteiro. Atualize o quadro antes de tentar novamente."
BUSY_MESSAGE = "A base de dados está ocupada. Tente novamente daqui a instantes."


def price_label(cents):
    return "Sem orçamento" if cents is None else f"{price_input(cents)} €"


def compare_diff_label(cents, lowest):
    if cents is None or lowest is None or cents == lowest:
        return "—"
    diff = cents - lowest
    label = f"+{price_input(diff)} €"
    if lowest == 0:
        return label
    return f"{label} · +{round(diff * 100 / lowest)}%"


def card_summary(row, today):
    row.price_label = price_label(row.price_cents)
    row.follow_label, row.follow_tone = follow_up_label(row.follow_up_on, today)


def follow_up_label(day, today):
    if day is None:
        return "", ""
    if day < today:
        return f"Em atraso · {day.strftime('%d/%m/%Y')}", "overdue"
    if day == today:
        return "Hoje", "today"
    return day.strftime("%d/%m/%Y"), ""


def search(rows, query):
    return rows.filter(
        Q(name__icontains=query)
        | Q(contact__icontains=query)
        | Q(phone__icontains=query)
        | Q(email__icontains=query)
        | Q(locality__icontains=query)
        | Q(nif__icontains=query)
        | Q(labels__name__icontains=query)
    ).distinct()


def db_busy(error):
    code = getattr(error.__cause__, "sqlite_errorcode", 0)
    return code & 255 in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}


def writing(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except OperationalError as error:
            if not db_busy(error):
                raise
            return HttpResponse(
                BUSY_MESSAGE, status=503, content_type="text/plain; charset=utf-8"
            )

    return wrapped


@require_safe
@never_cache
def health(request):
    try:
        list(Contractor.objects.values("id", "version", "price_cents")[:1])
    except DatabaseError:
        return HttpResponse("unavailable\n", status=503, content_type="text/plain")
    return HttpResponse("ok\n", content_type="text/plain")


@require_safe
@never_cache
def board(request):
    query = request.GET.get("q", "").strip()[:180]
    buckets = {code: [] for code in Status.values}
    today = timezone.localdate()
    for row in search(Contractor.objects.prefetch_related("labels"), query).order_by(
        "name", "id"
    ):
        card_summary(row, today)
        buckets[row.status].append(row)
    columns = [
        {"code": code, "label": label, "rows": buckets[code]}
        for code, label in Status.choices
    ]
    return render(
        request,
        "board.html",
        {"columns": columns, "query": query},
    )


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@writing
def create(request):
    form = ContractorForm(
        request.POST if request.method == "POST" else None, creating=True
    )
    if request.method == "POST" and form.is_valid():
        try:
            row = create_contractor(form.cleaned_data)
        except DuplicateContractor as duplicate:
            return render_create(
                request, form, status=422, duplicates=duplicate.matches
            )
        except OperationalError as error:
            if not db_busy(error):
                raise
            return render_create(request, form, status=503, error=BUSY_MESSAGE)
        return redirect("detail", pk=row.pk)
    return render_create(request, form, status=422 if form.is_bound else 200)


def render_create(request, form, *, status=200, **extra):
    context = {"form": form, "racius_form": RaciusForm(), **extra}
    return render(request, "detail.html", context, status=status)


IMPORT_FIELDS = {
    "name": "nome",
    "nif": "NIF",
    "address": "morada",
    "locality": "localidade",
    "phone": "telefone",
    "email": "email",
}


MANUAL_FIELDS = (
    "name",
    "contact",
    "phone",
    "email",
    "locality",
    "nif",
    "address",
    "source_url",
    "price_cents",
    "follow_up_on",
    "notes",
)


def manual_values(request):
    values = {}
    for field in MANUAL_FIELDS:
        value = request.POST.get(f"manual-{field}", "").strip()
        if value:
            values[field] = value
    return values


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
def import_racius(request):
    if request.method != "POST":
        return redirect("create")
    manual = manual_values(request)
    racius_form = RaciusForm(request.POST)
    if not racius_form.is_valid():
        return render_create(
            request,
            ContractorForm(creating=True, initial=manual),
            status=422,
            racius_form=racius_form,
        )
    source = racius_form.cleaned_data["url"]
    try:
        values = fetch_company(source)
    except RaciusError as error:
        return render_create(
            request,
            ContractorForm(creating=True, initial={**manual, "source_url": source}),
            status=502,
            racius_form=racius_form,
            racius_error=str(error),
            duplicates=matching_contractors({"source_url": source}),
        )
    merged = {**manual, **{key: value for key, value in values.items() if value}}
    return render_create(
        request,
        ContractorForm(creating=True, initial={**values, **merged}),
        racius_form=racius_form,
        preview=True,
        missing=[
            label for field, label in IMPORT_FIELDS.items() if not merged.get(field)
        ],
        duplicates=matching_contractors(values),
    )


def initials(row):
    values = {name: getattr(row, name) for name in ContractorForm.base_fields}
    values["price_cents"] = price_input(row.price_cents)
    values["labels"] = [label.pk for label in row.labels.all()]
    return values


def timeline(row):
    entries = [
        {"created_at": c.created_at, "text": c.text, "id": c.pk, "kind": "comment"}
        for c in row.comment_set.all()
    ]
    for event in row.changeevent_set.all():
        formatter = (
            price_label if event.kind == "price" else lambda value: Status(value).label
        )
        entries.append(
            {
                "created_at": event.created_at,
                "id": event.pk,
                "kind": event.kind,
                "label": event.get_kind_display(),
                "before": formatter(event.previous),
                "after": formatter(event.current),
            }
        )
    return sorted(entries, key=lambda e: (e["created_at"], e["kind"], e["id"]))


def render_detail(request, row, form=None, *, status=200, **extra):
    card_summary(row, timezone.localdate())
    context = {
        "contractor": row,
        "form": form if form is not None else ContractorEditForm(initial=initials(row)),
        "comment_form": CommentForm(),
        "timeline": timeline(row),
        **extra,
    }
    template = "ticket.html" if wants_ticket(request) else "detail.html"
    response = render(request, template, context, status=status)
    patch_vary_headers(response, ["X-Obra-Ticket"])
    return response


def wants_ticket(request):
    return request.headers.get("X-Obra-Ticket") == "1"


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@writing
def detail(request, pk):
    row = get_object_or_404(Contractor.objects.prefetch_related("labels"), pk=pk)
    if request.method != "POST":
        return render_detail(request, row)
    form = ContractorEditForm(request.POST)
    if not form.is_valid():
        return render_detail(request, row, form, status=422)
    values = form.cleaned_data.copy()
    version = values.pop("version")
    labels = values.pop("labels")
    label_name, label_color = values.pop("label_name"), values.pop("label_color")
    try:
        update_contractor(
            pk,
            version,
            values,
            labels=labels,
            new_label=(label_name, label_color) if label_name else None,
        )
    except DuplicateLabel:
        form.add_error(
            "label_name", "Já existe uma label com esse nome. Selecione-a na lista."
        )
        return render_detail(request, row, form, status=422)
    except DuplicateContractor as duplicate:
        return render_detail(
            request, row, form, status=422, duplicates=duplicate.matches
        )
    except Conflict as conflict:
        row = conflict.current
        draft = request.POST.copy()
        draft["version"] = str(row.version)
        current = initials(row)
        current.update(
            price_cents=price_label(row.price_cents),
            follow_up_on=row.follow_up_on.strftime("%d/%m/%Y")
            if row.follow_up_on
            else None,
        )
        values = [
            (field.label, current[name] or None)
            for name, field in ContractorForm.base_fields.items()
            if name != "version"
        ]
        values.append(
            ("Labels", ", ".join(label.name for label in row.labels.all()) or None)
        )
        return render_detail(
            request,
            row,
            ContractorEditForm(draft),
            status=409,
            conflict=True,
            current_values=values,
        )
    except OperationalError as error:
        if not db_busy(error):
            raise
        return render_detail(request, row, form, status=503, error=BUSY_MESSAGE)
    if wants_ticket(request):
        return render_detail(request, Contractor.objects.get(pk=pk))
    return redirect("detail", pk=pk)


@require_POST
@never_cache
@writing
def move(request, pk):
    form = MoveForm(request.POST)
    asynchronous = request.headers.get("Accept") == "application/json"
    if not form.is_valid():
        status, message = 422, "Estado ou versão inválidos. Atualize o quadro."
    else:
        target = form.cleaned_data["status"]
        try:
            version = update_contractor(
                pk, form.cleaned_data["version"], {"status": target}
            )
        except Conflict:
            status, message = 409, CONFLICT_MESSAGE
        else:
            return (
                JsonResponse({"status": target, "version": version})
                if asynchronous
                else redirect("board")
            )
    return (
        JsonResponse({"message": message}, status=status)
        if asynchronous
        else render(request, "error.html", {"message": message}, status=status)
    )


@require_POST
@never_cache
@writing
def comment(request, pk):
    row = get_object_or_404(Contractor, pk=pk)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return render_detail(
            request,
            row,
            status=422,
            comment_form=form,
            comment_error="Escreva um comentário válido.",
        )
    try:
        append_comment(pk, form.cleaned_data["text"])
    except OperationalError as error:
        if not db_busy(error):
            raise
        return render_detail(
            request, row, status=503, comment_form=form, comment_error=BUSY_MESSAGE
        )
    if wants_ticket(request):
        return render_detail(request, row)
    return redirect(reverse("detail", args=[pk]) + "#historico")


@require_safe
@never_cache
def compare(request):
    query = request.GET.get("q", "").strip()[:180]
    status = request.GET.get("status", "active")
    order = request.GET.get("order", "asc")
    only = request.GET.get("only") == "1"
    selected = {
        int(value)
        for value in request.GET.getlist("selected")
        if value.isascii() and value.isdecimal() and len(value) <= 18
    }
    rows = search(Contractor.objects.all(), query)
    if status in Status.values:
        rows = rows.filter(status=status)
    elif status != "all":
        status = "active"
        rows = rows.exclude(status=Status.DISCARDED)
    if only:
        rows = rows.filter(pk__in=selected)
    price_sort = (
        F("price_cents").desc(nulls_last=True)
        if order == "desc"
        else F("price_cents").asc(nulls_last=True)
    )
    rows = rows.order_by(price_sort, "name", "id")
    # Iterating the queryset caches its results, so the template sees these same
    # annotated objects (and rows.values_list() still runs its own query).
    prices = [row.price_cents for row in rows if row.price_cents is not None]
    lowest = min(prices) if prices else None
    for row in rows:
        row.price_label = price_label(row.price_cents)
        row.cheapest = lowest is not None and row.price_cents == lowest
        row.diff_label = compare_diff_label(row.price_cents, lowest)
    return render(
        request,
        "compare.html",
        {
            "rows": rows,
            "statuses": Status.choices,
            "query": query,
            "status": status,
            "order": order,
            "only": only,
            "selected": selected,
            "hidden_selection": sorted(selected - {row.pk for row in rows}),
        },
    )
