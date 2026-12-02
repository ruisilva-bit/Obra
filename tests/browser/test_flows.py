import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.browser
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    data = tmp_path_factory.mktemp("obra-runtime")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        environ = {
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "OBRA_SETTINGS": "production",
            "OBRA_SECRET_KEY": "synthetic-development-browser-fixture-not-a-production-key",
            "OBRA_ORIGIN": origin,
            "OBRA_DB_PATH": str(data / "obra.sqlite3"),
            "OBRA_STATIC_ROOT": str(data / "assets"),
            "OBRA_MAINTENANCE_FILE": str(data / "maintenance"),
        }
        for command in ("migrate", "collectstatic"):
            subprocess.run(
                [sys.executable, "manage.py", command, "--noinput", "--verbosity=0"],
                cwd=ROOT,
                env=environ,
                check=True,
            )
        with subprocess.Popen(
            [
                sys.executable,
                "-m",
                "gunicorn",
                "--bind",
                f"fd://{listener.fileno()}",
                "--workers",
                "2",
                "--no-control-socket",
                "config.wsgi:application",
            ],
            cwd=ROOT,
            env=environ,
            pass_fds=(listener.fileno(),),
        ) as server:
            try:
                for _ in range(100):
                    if server.poll() is not None:
                        pytest.fail(f"Gunicorn saiu com {server.returncode}")
                    try:
                        with urlopen(origin + "/healthz", timeout=0.1) as response:
                            if response.read() == b"ok\n":
                                break
                    except (URLError, TimeoutError):
                        time.sleep(0.05)
                else:
                    pytest.fail("Gunicorn não ficou pronto")
                yield origin
            finally:
                server.terminate()
                try:
                    server.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)


def create(page, app, name, price=""):
    page.goto(app + "/empreiteiros/novo/")
    page.get_by_label("Nome / empresa").fill(name)
    page.get_by_label("Preço global sem IVA (€)").fill(price)
    page.get_by_role("button", name="Criar empreiteiro").click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()
    return page.url


def screenshot(page, name):
    artifacts = os.environ.get("OBRA_SCREENSHOTS")
    if artifacts:
        directory = Path(artifacts)
        directory.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=directory / name, full_page=True)


def test_desktop_drag_conflict_and_history(browser, app):
    with (
        browser.new_context(viewport={"width": 1440, "height": 900}) as first,
        browser.new_context(viewport={"width": 1440, "height": 900}) as second,
    ):
        page, other = first.new_page(), second.new_page()
        errors, assets = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "response",
            lambda response: (
                assets.append(response.status) if "/static/" in response.url else None
            ),
        )
        page.goto(app + "/")
        expect(page.get_by_text("Sem empreiteiros")).to_have_count(5)
        screenshot(page, "vazio-1440.png")
        page.goto(app + "/?q=não%20existe")
        expect(page.get_by_text("Sem correspondências")).to_have_count(5)
        detail = create(page, app, "Construção Exemplo A", "0")
        other.goto(detail)
        page.get_by_label("Nome / empresa").fill("Construção Exemplo AA")
        page.get_by_role("button", name="Guardar").click()
        expect(
            page.get_by_role("heading", name="Construção Exemplo AA")
        ).to_be_visible()
        other.get_by_label("Nome / empresa").fill("Rascunho Exemplo")
        with other.expect_response(
            lambda response: (
                response.url == detail and response.request.method == "POST"
            )
        ) as conflict:
            other.get_by_role("button", name="Guardar").click()
        assert conflict.value.status == 409
        expect(other.get_by_label("Nome / empresa")).to_have_value("Rascunho Exemplo")
        expect(other.get_by_role("heading", name="Valores guardados")).to_be_visible()
        screenshot(other, "conflito-1440.png")
        other.get_by_role("button", name="Reaplicar rascunho").click()
        expect(
            other.get_by_role("heading", name="Rascunho Exemplo", exact=True)
        ).to_be_visible()
        payload = "<strong>Texto de exemplo</strong>"
        other.get_by_label("Novo comentário").fill(payload)
        other.get_by_role("button", name="Adicionar comentário").click()
        expect(other.get_by_text(payload, exact=True)).to_be_visible()
        page.goto(app + "/")
        expect(page.locator("[data-lane] h2")).to_have_count(5)
        card = page.get_by_role("article").filter(has_text="Rascunho Exemplo")
        target = page.locator('[data-lane="quote_received"]')
        card.locator("[data-grip]").drag_to(target)
        expect(target.get_by_role("link", name="Rascunho Exemplo")).to_be_visible()
        expect(page.get_by_role("status")).to_contain_text("Empreiteiro movido")
        screenshot(page, "quadro-1440.png")
        other.goto(app + "/")
        other.get_by_role("combobox").select_option("no_reply")
        other.get_by_role("button", name="Mover", exact=True).click()
        expect(other.get_by_role("status")).to_contain_text("Empreiteiro movido")
        pending = []
        page.route("**/estado/", lambda route: pending.append(route))
        card.get_by_role("combobox").select_option("discarded")
        card.get_by_role("button", name="Mover").click()
        expect(card).to_have_attribute("aria-busy", "true")
        expect(page.get_by_role("status")).to_have_text("A mover empreiteiro…")
        assert len(pending) == 1
        expect(target.get_by_role("link", name="Rascunho Exemplo")).to_be_visible()
        with page.expect_response(
            lambda response: response.url.endswith("/estado/")
        ) as conflict:
            pending[0].continue_()
        assert conflict.value.status == 409
        expect(page.get_by_role("status")).to_contain_text("Atualize o quadro")
        expect(target.get_by_role("combobox")).to_have_value("quote_received")
        page.reload()
        expect(
            page.locator('[data-lane="no_reply"]').get_by_role(
                "link", name="Rascunho Exemplo"
            )
        ).to_be_visible()
        assert not errors and assets and all(status in {200, 304} for status in assets)


def test_mobile_move_focus_filter_and_scroll(browser, app):
    with browser.new_context(
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
        locale="pt-PT",
    ) as phone:
        page = phone.new_page()
        create(page, app, "Equipa Exemplo B")
        page.goto(app + "/?q=Equipa")
        select = page.get_by_label("Estado de Equipa Exemplo B")
        select.select_option("quote_requested")
        button = page.get_by_role("button", name="Mover", exact=True)
        button.focus()
        button.press("Enter")
        expect(
            page.locator('[data-lane="quote_requested"]').get_by_role(
                "link", name="Equipa Exemplo B"
            )
        ).to_be_visible()
        expect(button).to_be_focused()
        screenshot(page, "quadro-390.png")
        select.select_option("quote_received")
        button.tap()
        expect(
            page.locator('[data-lane="quote_received"]').get_by_role(
                "link", name="Equipa Exemplo B"
            )
        ).to_be_visible()
        page.get_by_role("link", name="Comparar", exact=True).tap()
        page.get_by_role("checkbox", name="Selecionar Equipa Exemplo B").tap()
        page.get_by_role("checkbox", name="Só selecionados").tap()
        page.get_by_role("button", name="Aplicar").tap()
        expect(page.locator("tbody tr")).to_have_count(1)
        expect(page.get_by_text("Sem orçamento")).to_be_visible()
        grid = page.get_by_role("region", name="Grelha de orçamentos")
        assert grid.evaluate("el => el.scrollWidth > el.clientWidth")
        x_before = page.get_by_role(
            "columnheader", name="Nome", exact=True
        ).bounding_box()["x"]
        grid.evaluate("el => el.scrollLeft = 250")
        assert (
            page.get_by_role("columnheader", name="Nome", exact=True).bounding_box()[
                "x"
            ]
            == x_before
        )
        assert page.evaluate("document.documentElement.scrollWidth") == 390
        grid.evaluate("el => el.scrollLeft = 0")
        screenshot(page, "comparacao-390.png")
        page.get_by_label("Estado", exact=True).select_option("no_reply")
        page.get_by_role("button", name="Aplicar").tap()
        expect(page.get_by_role("heading", name="Sem correspondências")).to_be_visible()
        expect(page.locator("[data-selection]")).to_contain_text("1 na seleção")
        page.get_by_label("Estado", exact=True).select_option("active")
        page.get_by_role("button", name="Aplicar").tap()
        expect(
            page.get_by_role("checkbox", name="Selecionar Equipa Exemplo B")
        ).to_be_checked()
