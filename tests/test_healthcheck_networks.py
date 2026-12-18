from ipaddress import IPv4Network

import pytest
from django.test import Client

from config.networks import parse_client_nets

pytestmark = pytest.mark.django_db
LOCAL = {"HTTP_HOST": "127.0.0.1", "REMOTE_ADDR": "127.0.0.1"}


@pytest.fixture
def lan(settings):
    settings.CLIENT_NETS = (IPv4Network("192.168.100.0/24"),)


@pytest.mark.parametrize("host", ["127.0.0.1", "127.0.0.1:80"])
def test_local_healthcheck_get_and_head(lan, host):
    client = Client()
    got = client.get("/healthz", HTTP_HOST=host, REMOTE_ADDR="127.0.0.1")
    assert got.status_code == 200
    assert got.content == b"ok\n"
    head = client.head("/healthz", HTTP_HOST=host, REMOTE_ADDR="127.0.0.1")
    assert head.status_code == 200


@pytest.mark.parametrize(
    "path", ["/", "/comparar/", "/healthz/", "/static/obra.css", "/empreiteiros/novo/"]
)
def test_loopback_exception_is_only_healthz(lan, path):
    assert Client().get(path, **LOCAL).status_code in {400, 403, 404}


def test_loopback_exception_rejects_mutations_and_other_methods(lan):
    client = Client()
    assert client.post("/healthz", **LOCAL).status_code in {400, 403}
    assert client.post("/empreiteiros/novo/", {"name": "x"}, **LOCAL).status_code in {
        400,
        403,
    }
    assert client.options("/healthz", **LOCAL).status_code in {400, 403}


@pytest.mark.parametrize(
    "extra",
    [
        {"REMOTE_ADDR": "192.168.2.9"},  # par não local
        {"REMOTE_ADDR": "10.0.1.5"},  # rede Docker não autorizada
        {"HTTP_HOST": "127.0.0.1:9999"},  # porta errada
        {"HTTP_HOST": "localhost"},
        {"HTTP_HOST": "evil.test"},
    ],
)
def test_healthcheck_exception_requires_loopback_peer_and_host(lan, extra):
    assert Client().get("/healthz", **{**LOCAL, **extra}).status_code in {400, 403}


def test_forwarded_header_cannot_fake_loopback(lan):
    result = Client().get(
        "/healthz",
        HTTP_HOST="127.0.0.1",
        REMOTE_ADDR="10.0.1.5",
        HTTP_X_FORWARDED_FOR="127.0.0.1",
    )
    assert result.status_code in {400, 403}


def test_healthcheck_reports_unavailable_without_details(lan, monkeypatch):
    from django.db import DatabaseError

    from contractors import views

    def boom(*args, **kwargs):
        raise DatabaseError("segredo")

    monkeypatch.setattr(views.Contractor.objects, "values", boom)
    result = Client().get("/healthz", **LOCAL)
    assert result.status_code == 503
    assert b"segredo" not in result.content


def test_multiple_client_networks(settings):
    settings.CLIENT_NETS = parse_client_nets("192.168.100.0/24, 10.0.1.0/24")
    client = Client()
    for peer in ("192.168.100.7", "10.0.1.5"):
        assert client.get("/", REMOTE_ADDR=peer).status_code == 200
    for peer in ("10.0.2.5", "172.16.0.1"):
        assert client.get("/", REMOTE_ADDR=peer).status_code == 403
        assert client.get("/healthz", REMOTE_ADDR=peer).status_code == 403


def test_origin_and_maintenance_still_enforced_for_allowed_nets(settings, tmp_path):
    settings.CLIENT_NETS = parse_client_nets("10.0.1.0/24")
    settings.MAINTENANCE_FILE = tmp_path / "maintenance"
    settings.MAINTENANCE_FILE.touch()
    client = Client()
    bad = client.post(
        "/empreiteiros/novo/",
        {"name": "x"},
        REMOTE_ADDR="10.0.1.5",
        HTTP_ORIGIN="http://evil.test",
    )
    assert bad.status_code == 403
    paused = client.post("/empreiteiros/novo/", {"name": "x"}, REMOTE_ADDR="10.0.1.5")
    assert paused.status_code == 503


def test_parse_single_network_backwards_compatible():
    assert parse_client_nets("192.168.1.0/24") == (IPv4Network("192.168.1.0/24"),)


def test_parse_multiple_dedupes_and_strips():
    nets = parse_client_nets(" 192.168.1.0/24 ,10.0.1.0/24,192.168.1.0/24")
    assert nets == (IPv4Network("192.168.1.0/24"), IPv4Network("10.0.1.0/24"))


@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        ",",
        "192.168.1.0/24,",
        "192.168.1.0/24,,10.0.1.0/24",
        "banana",
        "192.168.1.5/24",  # bits de host
        "192.168.1.0/33",
        "::1/128",
        "0.0.0.0/0",
        "192.168.1.0/24;10.0.1.0/24",
    ],
)
def test_parse_rejects_invalid(value):
    with pytest.raises(ValueError):
        parse_client_nets(value)
