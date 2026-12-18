from datetime import date
from ipaddress import IPv4Network

import pytest
from django.test import Client

from contractors.models import Contractor, Label

pytestmark = pytest.mark.django_db


def test_create_only_name(client):
    result = client.post("/empreiteiros/novo/", {"name": "  Equipa Teste  "})
    assert result.status_code == 302
    board = client.get("/").content.decode()
    assert "Equipa Teste" in board
    assert "Sem orçamento" in board


@pytest.mark.parametrize("path", ["/", "/healthz", "/static/obra.css"])
def test_host_checked_on_every_route(path):
    assert Client().get(path, HTTP_HOST="not-allowed.test").status_code == 400


def test_mutation_requires_csrf_and_canonical_origin():
    client = Client(enforce_csrf_checks=True)
    url = "/empreiteiros/novo/"
    assert client.post(url, {"name": "Teste"}).status_code == 403
    assert client.get(url).status_code == 200
    data = {"name": "Teste", "csrfmiddlewaretoken": client.cookies["csrftoken"].value}
    assert (
        client.post(url, data, HTTP_ORIGIN="http://untrusted.test").status_code == 403
    )
    assert client.post(url, data, HTTP_ORIGIN="http://testserver").status_code == 302


def test_peer_boundary_does_not_trust_forwarded_address(settings):
    settings.CLIENT_NETS = (IPv4Network("192.168.1.0/24"),)
    client = Client()
    assert client.get("/healthz", REMOTE_ADDR="192.168.1.40").status_code == 200
    assert (
        client.get(
            "/healthz", REMOTE_ADDR="192.168.2.40", HTTP_X_FORWARDED_FOR="192.168.1.40"
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "field, value, query",
    [
        ("email", "ana.silva@exemplo.test", "silva@exemplo"),
        ("locality", "Vila Nova de Gaia", "nova de gaia"),
        ("nif", "501234567", "501234"),
    ],
)
@pytest.mark.parametrize("path", ["/", "/comparar/"])
def test_search_matches_email_locality_and_nif(client, path, field, value, query):
    Contractor.objects.create(name="Pesquisa de teste", **{field: value})
    Contractor.objects.create(name="Outro empreiteiro de teste")
    page = client.get(path, {"q": query}).content.decode()
    assert "Pesquisa de teste" in page
    assert "Outro empreiteiro de teste" not in page


@pytest.mark.parametrize("path", ["/", "/comparar/"])
def test_search_matches_label_name_once_per_contractor(client, path):
    row = Contractor.objects.create(name="Tripla de teste")
    row.labels.add(
        Label.objects.create(
            name="Urgente Norte", name_key="urgente norte", color="amber"
        ),
        Label.objects.create(name="Urgente Sul", name_key="urgente sul", color="blue"),
    )
    Contractor.objects.create(name="Sem etiqueta de teste")
    page = client.get(path, {"q": "urgente"}).content.decode()
    assert "Tripla de teste" in page
    assert "Sem etiqueta de teste" not in page
    assert (
        page.count(f'data-card="{row.pk}"')
        + page.count(f'name="selected" value="{row.pk}"')
        == 1
    )


def test_overdue_follow_up_shows_date(client):
    Contractor.objects.create(name="Atrasado de teste", follow_up_on=date(2025, 1, 1))
    page = client.get("/").content.decode()
    assert "Voltar a contactar · Em atraso · 01/01/2025" in page
