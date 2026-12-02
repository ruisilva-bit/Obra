from ipaddress import IPv4Network

import pytest
from django.test import Client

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
    settings.CLIENT_NET = IPv4Network("192.168.1.0/24")
    client = Client()
    assert client.get("/healthz", REMOTE_ADDR="192.168.1.40").status_code == 200
    assert (
        client.get(
            "/healthz", REMOTE_ADDR="192.168.2.40", HTTP_X_FORWARDED_FOR="192.168.1.40"
        ).status_code
        == 403
    )
