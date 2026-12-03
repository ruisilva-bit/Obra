import io
import socket
from http.client import HTTPResponse
from pathlib import Path
from threading import Event

import pytest
from django.test import Client
from django.urls import reverse

from contractors import racius
from contractors.models import Contractor

SOURCE = "https://www.racius.com/empresa-sintetica/"
PUBLIC_ADDRESS = ("93.184.216.34", 443)


@pytest.fixture
def profile():
    return (Path(__file__).parent / "fixtures/racius_company.html").read_text(
        encoding="utf-8"
    )


def test_parse_public_company_and_ignore_directory_contact(profile):
    assert racius.parse_company(profile) == {
        "name": "Empresa Sintética de Construção",
        "nif": "999999990",
        "address": "Rua de Exemplo, 12 0000-000 Distrito Exemplo",
        "locality": "Concelho Exemplo",
        "phone": "",
        "email": "",
    }


def test_parse_only_public_contact_of_company(profile):
    profile = profile.replace(
        '"taxID":',
        '"telephone": "+351 210 000 000", "email": "empresa@example.test", "taxID":',
    )
    company = racius.parse_company(profile)
    assert company["phone"] == "+351 210 000 000"
    assert company["email"] == "empresa@example.test"


def test_unknown_document_is_not_a_company():
    with pytest.raises(racius.RaciusError, match="identificar"):
        racius.parse_company("<html><title>Acesso indisponível</title></html>")


def test_ambiguous_company_is_not_prefilled(profile):
    extra = '<script type="application/ld+json">{"@type":"Corporation","name":"Outra empresa sintética","taxID":"999999991"}</script>'
    with pytest.raises(racius.RaciusError, match="várias fichas"):
        racius.parse_company(profile + extra)


def test_labelled_contact_outside_company_detail_is_not_imported(profile):
    unrelated = '<li class="detail__detail"><p class="detail__key-info">Telefone</p><p class="t--d-blue">210 000 000</p></li>'
    assert racius.parse_company(profile + unrelated)["phone"] == ""


def test_visible_municipality_requires_matching_identity_and_address(profile):
    wrong_identity = profile.replace(
        '<h3 class="company-info__data">999999990',
        '<h3 class="company-info__data">999999991',
    )
    wrong_address = profile.replace(
        "Rua de Exemplo, 12 0000-000", "Rua de Exemplo, 13 0000-000"
    )
    for html in (wrong_identity, wrong_address):
        company = racius.parse_company(html)
        assert company["locality"] == "Distrito Exemplo"
        assert company["address"] == "Rua de Exemplo, 12 0000-000 Distrito Exemplo"


def test_parser_failure_falls_back_to_manual_form(monkeypatch, profile):
    def malformed(self, markup):
        raise ValueError("Invalid HTML fixture")

    monkeypatch.setattr(racius.CompanyPage, "feed", malformed)
    with pytest.raises(racius.RaciusError, match="estrutura"):
        racius.parse_company(profile)


@pytest.mark.parametrize(
    "value",
    [
        "http://www.racius.com/empresa/",
        "https://other.invalid/empresa/",
        "https://www.racius.com.invalid/empresa/",
        "https://www.racius.com:444/empresa/",
        "https://user@www.racius.com/empresa/",
        "https://www.racius.com/",
        "https://www.racius.com/empresa/relatorio/",
        "https://www.racius.com/%2e%2e/",
        "https://www.racius.com/empresa/?q=1",
        "https://www.racius.com/empresa/#fragmento",
    ],
)
def test_invalid_url_never_reaches_resolver(monkeypatch, value):
    monkeypatch.setattr(
        racius, "resolve_public", lambda deadline: pytest.fail("Unexpected DNS")
    )
    with pytest.raises(racius.RaciusError, match="HTTPS"):
        racius.fetch_company(value)


@pytest.mark.parametrize(
    "blocked",
    [
        (socket.AF_INET, ("127.0.0.1", 443)),
        (socket.AF_INET, ("192.168.10.1", 443)),
        (socket.AF_INET, ("169.254.1.1", 443)),
        (socket.AF_INET, ("100.64.1.1", 443)),
        (socket.AF_INET, ("224.1.1.1", 443)),
        (socket.AF_INET6, ("::1", 443, 0, 0)),
        (socket.AF_INET6, ("::ffff:192.168.10.1", 443, 0, 0)),
        (socket.AF_INET6, ("fc00::1", 443, 0, 0)),
        (socket.AF_INET6, ("fe80::1", 443, 0, 3)),
    ],
)
def test_even_mixed_dns_answers_fail_closed(monkeypatch, blocked):
    family, address = blocked
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", PUBLIC_ADDRESS),
            (family, socket.SOCK_STREAM, 6, "", address),
        ],
    )
    monkeypatch.setattr(
        racius, "request_html", lambda *a: pytest.fail("Unexpected outbound request")
    )
    with pytest.raises(racius.RaciusError, match="destino"):
        racius.fetch_company(SOURCE)


def test_fetch_uses_exact_host_for_dns_and_passes_checked_endpoint(
    monkeypatch, profile
):
    def lookup(host, port, *, type):
        assert (host, port, type) == ("www.racius.com", 443, socket.SOCK_STREAM)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", PUBLIC_ADDRESS)]

    def fetch(path, endpoint, deadline):
        assert path == "/empresa-sintetica/"
        assert endpoint == (socket.AF_INET, PUBLIC_ADDRESS)
        assert 0 < racius.remaining(deadline) <= racius.TIMEOUT
        return profile

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(racius, "request_html", fetch)
    result = racius.fetch_company(SOURCE.replace(".com/", ".com:443/").rstrip("/"))
    assert result["source_url"] == SOURCE
    assert result["nif"] == "999999990"


def test_dns_timeout_and_slot_limit(monkeypatch):
    release = Event()
    started = Event()
    stopped = Event()

    def lookup(*args, **kwargs):
        started.set()
        release.wait(5)
        stopped.set()
        return []

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    monkeypatch.setattr(racius, "TIMEOUT", 0.1)
    monkeypatch.setattr(racius, "DNS_SLOTS", racius.BoundedSemaphore(1))
    try:
        with pytest.raises(racius.RaciusError, match="a tempo"):
            racius.fetch_company(SOURCE)
        assert started.is_set()
        with pytest.raises(racius.RaciusError, match="ocupada"):
            racius.fetch_company(SOURCE)
    finally:
        release.set()
        assert stopped.wait(2)


class BufferedResponseSocket:
    def __init__(self, response):
        self.response = response

    def makefile(self, mode):
        assert mode == "rb"
        return io.BytesIO(self.response)


class CountingResponseSocket(io.BytesIO):
    def recv_into(self, buffer, length):
        return self.readinto(memoryview(buffer)[:length])


def test_wire_budget_bounds_interim_responses_and_final_headers(monkeypatch):
    raw = (
        b"HTTP/1.1 100 Continue\r\nX-Test: ok\r\n\r\n" * 10
    ) + b"HTTP/1.1 200 OK\r\n\r\n"
    source = CountingResponseSocket(raw)
    monkeypatch.setattr(racius, "MAX_HTTP_BYTES", 128)
    stream = racius.BoundedHTTPStream(source, racius.monotonic() + 1)
    with (
        HTTPResponse(stream) as response,
        pytest.raises(racius.RaciusError, match="tamanho"),
    ):
        response.begin()
    assert source.tell() == 128


def test_bounded_wire_stream_accepts_normal_chunked_html():
    raw = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nTransfer-Encoding: chunked\r\n\r\n4\r\n<p/>\r\n0\r\n\r\n"
    source = CountingResponseSocket(raw)
    stream = racius.BoundedHTTPStream(source, racius.monotonic() + 1)
    with HTTPResponse(stream) as response:
        response.begin()
        assert racius.read_html(response) == "<p/>"


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (
            b"302 Found\r\nLocation: https://unsafe.invalid/company\r\n\r\n",
            "redirecionou",
        ),
        (b"403 Forbidden\r\n\r\n", "HTTP 403"),
        (b"200 OK\r\nContent-Type: application/pdf\r\n\r\n", "HTML"),
        (
            b"200 OK\r\nContent-Type: text/html\r\nContent-Disposition: attachment\r\n\r\n",
            "HTML",
        ),
        (
            b"200 OK\r\nContent-Type: text/html\r\nContent-Encoding: gzip\r\n\r\n",
            "HTML",
        ),
        (
            b"200 OK\r\nContent-Type: text/html\r\nContent-Length: 900000\r\n\r\n",
            "tamanho",
        ),
        (
            b"200 OK\r\nContent-Type: text/html\r\n\r\n"
            + b"x" * (racius.MAX_BYTES + 1),
            "tamanho",
        ),
        (
            b"200 OK\r\nContent-Type: text/html\r\nContent-Length: 4\r\n\r\nx",
            "incompleta",
        ),
    ],
)
def test_http_limits(raw, message):
    with HTTPResponse(BufferedResponseSocket(b"HTTP/1.1 " + raw)) as response:
        response.begin()
        with pytest.raises(racius.RaciusError, match=message):
            racius.read_html(response)


@pytest.mark.django_db
def test_import_previews_then_saves_edited_values(client, monkeypatch, profile):
    def fixture_fetch(source):
        return {**racius.parse_company(profile), "source_url": source}

    monkeypatch.setattr("contractors.views.fetch_company", fixture_fetch)
    response = client.post(reverse("import_racius"), {"url": SOURCE})
    assert response.status_code == 200
    assert not Contractor.objects.exists()
    assert response.context["form"]["nif"].value() == "999999990"
    assert response.context["missing"] == ["telefone", "email"]
    posted = {**response.context["form"].initial, "name": "Nome revisto"}
    response = client.post(reverse("create"), posted)
    assert response.status_code == 302
    row = Contractor.objects.get()
    assert (row.name, row.nif, row.source_url, row.phone, row.email) == (
        "Nome revisto",
        "999999990",
        SOURCE,
        "",
        "",
    )
    duplicate_preview = client.post(reverse("import_racius"), {"url": SOURCE})
    assert duplicate_preview.context["duplicates"] == [row]
    for duplicate in ({"nif": row.nif}, {"source_url": SOURCE.rstrip("/")}):
        response = client.post(reverse("create"), {"name": "Duplicado", **duplicate})
        assert response.status_code == 422
        assert reverse("detail", args=[row.pk]) in response.content.decode()
        assert Contractor.objects.get().name == "Nome revisto"


@pytest.mark.django_db
def test_import_failure_offers_manual_form(client, monkeypatch):
    def unavailable(source):
        raise racius.RaciusError("Ficha indisponível.")

    monkeypatch.setattr("contractors.views.fetch_company", unavailable)
    response = client.post(reverse("import_racius"), {"url": SOURCE})
    assert response.status_code == 502
    assert not Contractor.objects.exists()
    assert response.context["form"]["source_url"].value() == SOURCE
    assert "preenchimento manual" in response.content.decode()
    assert (
        client.post(
            reverse("create"), {"name": "Ficha manual", "source_url": SOURCE}
        ).status_code
        == 302
    )


@pytest.mark.django_db
def test_import_endpoint_respects_csrf_origin_and_input(client, monkeypatch):
    monkeypatch.setattr(
        "contractors.views.fetch_company", lambda url: pytest.fail("Unexpected fetch")
    )
    url = reverse("import_racius")
    guarded = Client(enforce_csrf_checks=True)
    redirect = guarded.get(url)
    assert (redirect.status_code, redirect.url) == (302, reverse("create"))
    assert guarded.head(url).status_code == 302
    assert client.put(url).status_code == 405
    assert guarded.post(url, {"url": SOURCE}).status_code == 403
    guarded.get(reverse("create"))
    data = {"url": SOURCE, "csrfmiddlewaretoken": guarded.cookies["csrftoken"].value}
    assert (
        guarded.post(url, data, HTTP_ORIGIN="http://other.invalid").status_code == 403
    )
    assert (
        client.post(url, {"url": "https://other.invalid/empresa/"}).status_code == 422
    )
    assert not Contractor.objects.exists()


@pytest.mark.django_db
def test_failed_import_keeps_manual_values(client, monkeypatch):
    def unavailable(source):
        raise racius.RaciusError("Ficha indisponível.")

    monkeypatch.setattr("contractors.views.fetch_company", unavailable)
    response = client.post(
        reverse("import_racius"),
        {"url": SOURCE, "manual-name": "Feito à mão", "manual-phone": "912345678"},
    )
    form = response.context["form"]
    assert (form["name"].value(), form["phone"].value()) == ("Feito à mão", "912345678")
    assert form["source_url"].value() == SOURCE


@pytest.mark.django_db
def test_invalid_import_url_keeps_manual_values(client):
    response = client.post(
        reverse("import_racius"),
        {"url": "https://other.invalid/x/", "manual-name": "Feito à mão"},
    )
    assert response.status_code == 422
    assert response.context["form"]["name"].value() == "Feito à mão"


@pytest.mark.django_db
def test_successful_import_fills_only_empty_values_from_manual(
    client, monkeypatch, profile
):
    def fixture_fetch(source):
        return {**racius.parse_company(profile), "source_url": source}

    monkeypatch.setattr("contractors.views.fetch_company", fixture_fetch)
    response = client.post(
        reverse("import_racius"),
        {
            "url": SOURCE,
            "manual-name": "Nome manual",
            "manual-phone": "912345678",
            "manual-notes": "Nota manual",
        },
    )
    form = response.context["form"]
    assert form["name"].value() != "Nome manual"
    assert form["phone"].value() == "912345678"
    assert form["notes"].value() == "Nota manual"
    assert form["nif"].value() == "999999990"
