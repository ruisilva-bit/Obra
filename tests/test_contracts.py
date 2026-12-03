from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from threading import Barrier

import pytest
from django.db import IntegrityError, connection, connections, transaction
from django.utils import timezone

from contractors.models import ChangeEvent, Contractor, Status
from contractors.services import Conflict, update_contractor

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "value,cents",
    [
        ("", None),
        ("0", 0),
        ("1234,5", 123450),
        ("1.234,56", 123456),
        ("92233720368547758,07", 9223372036854775807),
    ],
)
def test_valid_price(client, value, cents):
    assert (
        client.post(
            "/empreiteiros/novo/", {"name": "Teste", "price_cents": value}
        ).status_code
        == 302
    )
    assert Contractor.objects.get().price_cents == cents


@pytest.mark.parametrize(
    "value", ["-1", "12.34,56", "1,234", "1e3", "92233720368547758,08"]
)
def test_invalid_price(client, value):
    assert (
        client.post(
            "/empreiteiros/novo/", {"name": "Teste", "price_cents": value}
        ).status_code
        == 422
    )
    assert not Contractor.objects.exists()


@pytest.mark.parametrize(
    "column, value",
    [("price_cents", 1.5), ("price_cents", -1), ("status", "invalid"), ("version", 0)],
)
def test_sqlite_constraints(column, value):
    row = Contractor.objects.create(name="Teste")
    with (
        pytest.raises(IntegrityError),
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        cursor.execute(
            "UPDATE contractors_contractor SET " + column + " = %s WHERE id = %s",
            [value, row.pk],
        )


def test_detail_preserves_draft_on_conflict(client):
    row = Contractor.objects.create(name="Inicial")
    detail = f"/empreiteiros/{row.pk}/"
    assert (
        client.post(
            detail,
            {
                "name": "Guardado",
                "status": "quote_received",
                "version": 1,
                "price_cents": "0",
            },
        ).status_code
        == 302
    )
    response = client.post(
        detail, {"name": "Rascunho", "status": "to_contact", "version": 1}
    )
    assert response.status_code == 409
    assert b"Rascunho" in response.content and b"Guardado" in response.content
    assert Contractor.objects.get().name == "Guardado"
    assert list(
        ChangeEvent.objects.order_by("id").values_list("kind", "previous", "current")
    ) == [("price", None, 0)]
    assert Contractor.objects.get().status == Status.TO_CONTACT


def test_event_failure_rolls_back_transaction():
    row = Contractor.objects.create(name="Teste")
    with connection.cursor() as cursor:
        cursor.execute(
            "CREATE TEMP TRIGGER fail_event BEFORE INSERT ON contractors_changeevent BEGIN SELECT RAISE(ABORT, 'fixture event blocked'); END"
        )
    try:
        with pytest.raises(IntegrityError, match="fixture event blocked"):
            update_contractor(row.pk, 1, {"price_cents": 99})
        row.refresh_from_db()
        assert row.price_cents is None and row.version == 1
    finally:
        with connection.cursor() as cursor:
            cursor.execute("DROP TRIGGER fail_event")


@pytest.mark.django_db(transaction=True)
def test_two_writers_use_independent_connections():
    row = Contractor.objects.create(name="Teste")
    barrier = Barrier(2, timeout=5)

    def write(price):
        try:
            barrier.wait()
            update_contractor(row.pk, 1, {"price_cents": price})
        except Conflict:
            return None
        else:
            return price
        finally:
            connections.close_all()

    assert (
        not connection.settings_dict["NAME"].startswith("file:memory")
        if isinstance(connection.settings_dict["NAME"], str)
        else connection.settings_dict["NAME"].is_file()
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [price for price in pool.map(write, (0, 115)) if price is not None]
    assert len(winners) == 1
    assert Contractor.objects.get().price_cents == winners[0]
    assert ChangeEvent.objects.get().current == winners[0]


def test_comments_are_ordered_escaped_and_independent(client):
    row = Contractor.objects.create(name="<b>Teste</b>")
    url = f"/empreiteiros/{row.pk}/comentarios/"
    for value in ("<script>teste</script>", "Segundo comentário"):
        assert client.post(url, {"text": value}).status_code == 302
    page = client.get(f"/empreiteiros/{row.pk}/").content.decode()
    assert page.index("&lt;script&gt;teste&lt;/script&gt;") < page.index(
        "Segundo comentário"
    )
    assert "<b>Teste</b>" not in page
    assert Contractor.objects.get().version == 1


@pytest.mark.parametrize(
    "utc, today",
    [
        (datetime(2026, 6, 5, 23, 5, tzinfo=UTC), date(2026, 6, 6)),
        (datetime(2026, 3, 29, 0, 59, tzinfo=UTC), date(2026, 3, 29)),
        (datetime(2026, 3, 29, 1, 1, tzinfo=UTC), date(2026, 3, 29)),
    ],
)
def test_return_uses_lisbon_day(client, monkeypatch, utc, today):
    monkeypatch.setattr(timezone, "now", lambda: utc)
    Contractor.objects.create(name="Hoje de teste", follow_up_on=today)
    Contractor.objects.create(name="Em atraso de teste", follow_up_on=date(2025, 1, 1))
    Contractor.objects.create(name="Futuro de teste", follow_up_on=date(2027, 1, 1))
    page = client.get("/").content.decode()
    for hint in (
        "Voltar a contactar · Hoje",
        "Voltar a contactar · Em atraso · 01/01/2025",
        "Voltar a contactar · 01/01/2027",
    ):
        assert hint in page
    assert set(Contractor.objects.values_list("status", flat=True)) == {
        Status.TO_CONTACT
    }


@pytest.mark.parametrize(
    "order, names",
    [
        ("asc", ["Zero", "Nove", "Cem", "Sem preço"]),
        ("desc", ["Cem", "Nove", "Zero", "Sem preço"]),
    ],
)
def test_compare_order_and_exclusion(client, order, names):
    for name, price in [
        ("Zero", 0),
        ("Nove", 900),
        ("Cem", 10000),
        ("Sem preço", None),
    ]:
        Contractor.objects.create(name=name, price_cents=price)
    Contractor.objects.create(name="Oculto", status=Status.DISCARDED)
    response = client.get("/comparar/", {"order": order})
    assert response.status_code == 200
    assert [row.name for row in response.context["rows"]] == names
    assert list(
        client.get("/comparar/", {"status": "discarded"})
        .context["rows"]
        .values_list("name", flat=True)
    ) == ["Oculto"]
