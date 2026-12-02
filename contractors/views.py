import sqlite3
from functools import wraps

from django.db import DatabaseError, OperationalError
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_http_methods,
    require_POST,
    require_safe,
)

from .forms import CommentForm, ContractorForm, MoveForm, price_input
from .models import Contractor, Status
from .services import Conflict, append_comment, update_contractor

CONFLICT_MESSAGE = "Outra sessão alterou este empreiteiro. Atualize o quadro antes de tentar novamente."
BUSY_MESSAGE = "A base de dados está ocupada. Tente novamente daqui a instantes."


def price_label(cents):
    return "Sem orçamento" if cents is None else f"{price_input(cents)} €"


def follow_up_label(day, today):
    if day is None:
        return "", ""
    if day < today:
        return "Em atraso", "overdue"
    if day == today:
        return "Hoje", "today"
    return day.strftime("%d/%m/%Y"), ""


def search(rows, query):
    return rows.filter(
        Q(name__icontains=query)
        | Q(contact__icontains=query)
        | Q(phone__icontains=query)
    )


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
    for row in search(Contractor.objects.all(), query).order_by("name", "id"):
        row.price_label = price_label(row.price_cents)
        row.follow_label, row.follow_tone = follow_up_label(row.follow_up_on, today)
        buckets[row.status].append(row)
    columns = [
        {"code": code, "label": label, "rows": buckets[code]}
        for code, label in Status.choices
    ]
    return render(
        request,
        "board.html",
        {"columns": columns, "statuses": Status.choices, "query": query},
    )


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@writing
def create(request):
    form = ContractorForm(
        request.POST if request.method == "POST" else None, creating=True
    )
    if request.method == "POST" and form.is_valid():
        row = Contractor.objects.create(**form.cleaned_data)
        return redirect("detail", pk=row.pk)
    return render(
        request, "detail.html", {"form": form}, status=422 if form.is_bound else 200
    )


def initials(row):
    values = {name: getattr(row, name) for name in ContractorForm.base_fields}
    values["price_cents"] = price_input(row.price_cents)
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
    row.price_label = price_label(row.price_cents)
    context = {
        "contractor": row,
        "form": form if form is not None else ContractorForm(initial=initials(row)),
        "comment_form": CommentForm(),
        "timeline": timeline(row),
        **extra,
    }
    return render(request, "detail.html", context, status=status)


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
@writing
def detail(request, pk):
    row = get_object_or_404(Contractor, pk=pk)
    if request.method != "POST":
        return render_detail(request, row)
    form = ContractorForm(request.POST)
    if not form.is_valid():
        return render_detail(request, row, form, status=422)
    version = form.cleaned_data.pop("version")
    try:
        update_contractor(pk, version, form.cleaned_data)
    except Conflict as conflict:
        row = conflict.current
        draft = request.POST.copy()
        draft["version"] = str(row.version)
        current = initials(row)
        current.update(
            status=row.get_status_display(),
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
        return render_detail(
            request,
            row,
            ContractorForm(draft),
            status=409,
            conflict=True,
            current_values=values,
        )
    except OperationalError as error:
        if not db_busy(error):
            raise
        return render_detail(request, row, form, status=503, error=BUSY_MESSAGE)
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
    for row in rows:
        row.price_label = price_label(row.price_cents)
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
