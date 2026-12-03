import pytest

from contractors.models import Contractor

pytestmark = pytest.mark.django_db


def row_html(html, name):
    for chunk in html.split("<tr")[1:]:
        if name in chunk:
            return chunk.split("</tr>")[0]
    raise AssertionError(f"row {name!r} not found")


def test_lowest_price_is_marked_cheapest(client):
    Contractor.objects.create(name="Barato teste", price_cents=10000)
    Contractor.objects.create(name="Caro teste", price_cents=15000)
    Contractor.objects.create(name="Sem preco teste")
    html = client.get("/comparar/").content.decode()

    cheap = row_html(html, "Barato teste")
    assert cheap.startswith(' class="cheapest">')
    assert '<span class="badge-cheapest">Mais baixo</span>' in cheap
    assert "cheapest" not in row_html(html, "Caro teste")
    assert "Mais baixo" not in row_html(html, "Caro teste")
    assert "Mais baixo" not in row_html(html, "Sem preco teste")


def test_tied_lowest_rows_are_all_marked(client):
    Contractor.objects.create(name="Empate A teste", price_cents=8000)
    Contractor.objects.create(name="Empate B teste", price_cents=8000)
    Contractor.objects.create(name="Mais caro teste", price_cents=9000)
    html = client.get("/comparar/").content.decode()

    assert "Mais baixo" in row_html(html, "Empate A teste")
    assert "Mais baixo" in row_html(html, "Empate B teste")
    assert "Mais baixo" not in row_html(html, "Mais caro teste")


def test_difference_column_header_follows_price(client):
    Contractor.objects.create(name="Cabecalho teste", price_cents=100)
    html = client.get("/comparar/").content.decode()

    assert 'Preço sem IVA</th><th scope="col">Diferença</th>' in html


def test_difference_shows_euros_and_percent(client):
    Contractor.objects.create(name="Base teste", price_cents=10000)
    Contractor.objects.create(name="Acima teste", price_cents=15000)
    html = client.get("/comparar/").content.decode()

    assert '<td class="diff">+50,00 € · +50%</td>' in html
    assert '<td class="diff">—</td>' in row_html(html, "Base teste")


def test_difference_without_percent_when_lowest_is_zero(client):
    Contractor.objects.create(name="Zero teste", price_cents=0)
    Contractor.objects.create(name="Cem teste", price_cents=10000)
    html = client.get("/comparar/").content.decode()

    assert "Mais baixo" in row_html(html, "Zero teste")
    assert '<td class="diff">—</td>' in row_html(html, "Zero teste")
    assert '<td class="diff">+100,00 €</td>' in html
    assert "%" not in row_html(html, "Cem teste").split('class="diff"')[1]


def test_row_without_price_shows_dash_difference(client):
    Contractor.objects.create(name="Base sem teste", price_cents=5000)
    Contractor.objects.create(name="Sem orcamento teste")
    html = client.get("/comparar/").content.decode()

    row = row_html(html, "Sem orcamento teste")
    assert "Sem orçamento" in row
    assert '<td class="diff">—</td>' in row
