import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse

from contractors.models import Contractor, Label


@pytest.mark.django_db
def test_label_version_duplicates_and_reuse(client):
    first = Contractor.objects.create(name="Primeira ficha")
    second = Contractor.objects.create(name="Segunda ficha")
    first_url = reverse("detail", args=[first.pk])
    second_url = reverse("detail", args=[second.pk])
    data = {
        "name": first.name,
        "version": 1,
        "label_name": "  Prioridade  ",
        "label_color": "amber",
    }
    assert client.post(first_url, data).status_code == 302
    label = Label.objects.get()
    assert (label.name, label.color) == ("Prioridade", "amber")
    first.refresh_from_db()
    assert first.version == 2
    assert list(first.labels.all()) == [label]
    result = client.post(first_url, {**data, "label_name": "Rascunho"})
    assert result.status_code == 409
    assert not Label.objects.filter(name="Rascunho").exists()
    assert result.context["form"]["label_name"].value() == "Rascunho"
    result = client.post(
        second_url, {**data, "name": second.name, "label_name": "PRIORIDADE"}
    )
    assert result.status_code == 422
    assert "Já existe uma label com esse nome" in result.content.decode()
    assert not second.labels.exists()
    assert (
        client.post(
            second_url,
            {
                "name": second.name,
                "version": 1,
                "labels": [label.pk],
                "label_name": "Visita",
                "label_color": "blue",
            },
        ).status_code
        == 302
    )
    assert list(second.labels.values_list("name", flat=True)) == [
        "Prioridade",
        "Visita",
    ]
    assert client.post(first_url, {"name": first.name, "version": 2}).status_code == 302
    assert not first.labels.exists()
    assert second.labels.count() == Label.objects.count() == 2


@pytest.mark.django_db
def test_invalid_label_color_rolls_back_contact_edit(client):
    row = Contractor.objects.create(name="Antes")
    response = client.post(
        reverse("detail", args=[row.pk]),
        {
            "version": 1,
            "name": "Depois",
            "label_name": "Nova",
            "label_color": "not-in-palette",
        },
    )
    assert response.status_code == 422
    row.refresh_from_db()
    assert row.name == "Antes" and not Label.objects.exists()


def test_contact_links_normalize_and_keep_addresses_in_uri_path():
    row = Contractor(phone="+351 (210) 000-000", email="obra+equipa@example.test")
    assert row.tel_uri == "tel:+351210000000"
    assert row.mailto_uri == "mailto:obra%2Bequipa@example.test"
    row.phone = "+351 210 000 000, 210 000 001"
    row.email = "contacto@example.test\nBcc: other@example.test"
    assert row.tel_uri == row.mailto_uri == ""


@pytest.mark.django_db(transaction=True)
def test_forward_migrations_keep_existing_contacts_comments_and_events():
    base = [("contractors", "0001_initial")]
    executor = MigrationExecutor(connection)
    target = executor.loader.graph.leaf_nodes()
    executor.migrate(base)
    old = executor.loader.project_state(base).apps
    try:
        row = old.get_model("contractors", "Contractor").objects.create(
            name="Contacto anterior",
            contact="Pessoa sintética",
            phone="210 000 000",
            email="obra@example.test",
            locality="Localidade teste",
            price_cents=12599,
            status="quote_received",
            version=5,
        )
        old.get_model("contractors", "Comment").objects.create(
            contractor=row, text="Nota anterior"
        )
        old.get_model("contractors", "ChangeEvent").objects.create(
            contractor=row,
            kind="price",
            previous=None,
            current=12599,
        )
    finally:
        MigrationExecutor(connection).migrate(target)
    migrated = Contractor.objects.get(pk=row.pk)
    for field in (
        "name",
        "contact",
        "phone",
        "email",
        "locality",
        "price_cents",
        "status",
        "version",
        "created_at",
        "updated_at",
    ):
        assert getattr(migrated, field) == getattr(row, field)
    assert migrated.comment_set.get().text == "Nota anterior"
    assert migrated.changeevent_set.get().current == 12599
    assert not migrated.labels.exists()
    assert migrated.nif == migrated.address == migrated.source_url == ""
