import pytest
from django.test import Client, override_settings

from contractors.models import Contractor

pytestmark = pytest.mark.django_db


@override_settings(DEBUG=False)
def test_unknown_url_uses_portuguese_404_page():
    result = Client().get("/xyz")
    html = result.content.decode()

    assert result.status_code == 404
    assert "<title>Página não encontrada · Obra</title>" in html
    assert "<h1>Página não encontrada</h1>" in html
    assert "A página ou ficha que procura não existe ou foi removida." in html
    assert 'href="/">Voltar ao quadro</a>' in html
    assert "Page not found" not in html


@override_settings(DEBUG=False)
def test_missing_contractor_uses_portuguese_404_page():
    contractor = Contractor.objects.create(name="Apagado teste")
    pk = contractor.pk
    contractor.delete()

    result = Client().get(f"/empreiteiros/{pk}/")

    assert result.status_code == 404
    assert "Página não encontrada" in result.content.decode()
