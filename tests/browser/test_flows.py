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


@pytest.fixture
def app(tmp_path):
    data = tmp_path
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


def test_ticket_preserves_board_and_discard_confirmation(browser, app):
    with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
        page = context.new_page()
        create(page, app, "Ticket Exemplo C")
        board_url = app + "/?q=Ticket"
        page.goto(board_url)
        opener = page.get_by_role("link", name="Ticket Exemplo C")
        page.get_by_role("article").get_by_text("Sem orçamento").click()
        ticket = page.get_by_role("dialog", name="Ticket Exemplo C")
        expect(ticket).to_be_visible(timeout=2000)
        assert page.url == board_url
        expect(ticket.get_by_role("combobox")).to_have_count(0)
        expect(ticket.get_by_role("button", name="Fechar ficha")).to_be_focused()
        name = ticket.get_by_label("Nome / empresa")
        name.fill("Ticket Editado C")
        page.once("dialog", lambda confirmation: confirmation.dismiss())
        page.keyboard.press("Escape")
        expect(name).to_have_value("Ticket Editado C")
        page.once("dialog", lambda confirmation: confirmation.accept())
        ticket.get_by_role("button", name="Fechar ficha").click()
        expect(ticket).not_to_be_visible()
        expect(opener).to_be_focused()
        expect(page.get_by_role("searchbox")).to_have_value("Ticket")
        opener.press("Enter")
        expect(name).to_have_value("Ticket Exemplo C")
        price = ticket.get_by_label("Preço global sem IVA (€)")
        price.fill("-1")
        ticket.get_by_role("button", name="Guardar").click()
        expect(ticket.get_by_role("alert")).to_have_text(
            "Corrija os campos assinalados."
        )
        expect(price).to_have_value("-1")
        price.fill("")
        name.fill("Ticket Editado C")
        ticket.get_by_role("button", name="Guardar").click()
        revised = page.get_by_role("dialog", name="Ticket Editado C")
        expect(revised.get_by_role("status")).to_have_text("Ficha guardada.")
        screenshot(page, "ticket-1440.png")
        page.keyboard.press("Escape")
        expect(page.get_by_role("link", name="Ticket Editado C")).to_be_focused()
        assert page.url == board_url


def position(locator):
    box = locator.bounding_box()
    return {"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}


def mouse_drag(page, grip, target):
    source, destination = position(grip), position(target)
    page.mouse.move(**source)
    page.mouse.down()
    page.mouse.move(**destination, steps=12)
    page.mouse.up()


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
        other.goto(app + "/?q=Construção")
        other.get_by_role("link", name="Construção Exemplo A").click()
        expect(other.get_by_role("dialog")).to_be_visible()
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
            other.get_by_role("dialog", name="Rascunho Exemplo", exact=True)
        ).to_be_visible()
        payload = "<strong>Texto de exemplo</strong>"
        other.get_by_label("Observações").fill("Rascunho que não é comentário")
        other.get_by_label("Novo comentário").fill(payload)
        other.get_by_role("button", name="Adicionar comentário").click()
        expect(other.get_by_text(payload, exact=True)).to_be_visible()
        expect(other.get_by_label("Observações")).to_have_value(
            "Rascunho que não é comentário"
        )
        page.goto(app + "/")
        expect(page.locator("[data-lane] h2")).to_have_count(5)
        card = page.get_by_role("article").filter(has_text="Rascunho Exemplo")
        target = page.locator('[data-lane="quote_received"]')
        assert page.get_by_role("combobox").count() == 0
        mouse_drag(page, card.locator("[data-grip]"), target)
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(target.get_by_role("link", name="Rascunho Exemplo")).to_be_visible()
        expect(page.get_by_role("status")).to_contain_text("Empreiteiro movido")
        screenshot(page, "quadro-1440.png")
        other.goto(app + "/")
        mouse_drag(
            other,
            other.get_by_role("button", name="Arrastar cartão: Rascunho Exemplo"),
            other.locator('[data-lane="no_reply"]'),
        )
        expect(other.get_by_role("status")).to_contain_text("Empreiteiro movido")
        pending = []
        page.route("**/estado/", lambda route: pending.append(route))
        mouse_drag(
            page, card.locator("[data-grip]"), page.locator('[data-lane="discarded"]')
        )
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
        expect(target.get_by_role("link", name="Rascunho Exemplo")).to_be_visible()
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
        grip = page.get_by_role("button", name="Arrastar cartão: Equipa Exemplo B")
        opener = page.get_by_role("link", name="Equipa Exemplo B")
        opener.tap()
        ticket = page.get_by_role("dialog", name="Equipa Exemplo B")
        expect(ticket.get_by_label("Nome / empresa")).to_be_visible()
        assert ticket.locator("[data-ticket-scroll]").evaluate(
            "el => el.scrollHeight > el.clientHeight"
        )
        screenshot(page, "ticket-390.png")
        ticket.get_by_role("button", name="Fechar ficha").tap()
        expect(opener).to_be_focused()
        grip.press("Space")
        grip.press("ArrowDown")
        grip.press("Escape")
        expect(page.get_by_role("status")).to_contain_text("Arrasto cancelado")
        for key in ("Space", "ArrowDown", "ArrowDown", "Space"):
            grip.press(key)
        expect(
            page.locator('[data-lane="quote_requested"]').get_by_role(
                "link", name="Equipa Exemplo B"
            )
        ).to_be_visible()
        expect(grip).to_be_focused()
        screenshot(page, "quadro-390.png")
        target = page.locator('[data-lane="quote_received"]')
        target.evaluate("el => el.scrollIntoView({block: 'center'})")
        source, destination = position(grip), position(target)
        assert 0 < source["y"] < destination["y"] < 844
        cdp = phone.new_cdp_session(page)
        for kind, points in (
            ("touchStart", [source]),
            ("touchMove", [destination]),
            ("touchEnd", []),
        ):
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(
            page.locator('[data-lane="quote_received"]').get_by_role(
                "link", name="Equipa Exemplo B"
            )
        ).to_be_visible()
        cdp.detach()
        page.reload()
        expect(target.get_by_role("link", name="Equipa Exemplo B")).to_be_visible()
        page.get_by_role("link", name="Comparar", exact=True).tap()
        expect(page).to_have_url(app + "/comparar/")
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


@pytest.mark.parametrize("width", [1440, 390])
def test_labels_contacts_and_theme(browser, app, width):
    mobile = width == 390
    with browser.new_context(
        viewport={"width": width, "height": 844},
        locale="pt-PT",
        color_scheme="light",
        has_touch=mobile,
        is_mobile=mobile,
    ) as context:
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        create(page, app, "Construção Sintética", "2.450,50")
        page.get_by_label("Telefone").fill("+351 (210) 000-000")
        page.get_by_role("textbox", name="Email:", exact=True).fill(
            "equipa+obra@example.test"
        )
        with page.expect_response(
            lambda response: (
                response.status == 302 and response.request.method == "POST"
            )
        ):
            page.get_by_role("button", name="Guardar").click()
        page.goto(app + "/")
        opener = page.get_by_role("link", name="Construção Sintética")
        opener.tap() if mobile else opener.click()
        ticket = page.get_by_role("dialog")
        expect(
            ticket.get_by_role("link", name="Ligar para +351 (210) 000-000")
        ).to_have_attribute("href", "tel:+351210000000")
        expect(
            ticket.get_by_role("link", name="Escrever para equipa+obra@example.test")
        ).to_have_attribute("href", "mailto:equipa%2Bobra@example.test")
        for label, color in [("Visita", "Azul"), ("Prioridade", "Âmbar")]:
            ticket.get_by_label("Nome da nova label").fill(label)
            ticket.get_by_role("radio", name=color).check()
            ticket.get_by_role("button", name="Guardar").click()
            expect(ticket.get_by_role("checkbox", name=label)).to_be_checked()
        ticket.get_by_role("button", name="Fechar ficha").click()
        card = page.get_by_role("article")
        chips = card.locator(".label-chip")
        expect(chips).to_have_text(["Prioridade", "Visita"])
        assert card.locator(".card-labels").evaluate(
            "el => Math.abs(el.getBoundingClientRect().right - el.lastElementChild.getBoundingClientRect().right) < 1"
        )
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        screenshot(page, f"labels-claro-{width}.png")
        assert_chip_contrast(chips)
        page.evaluate("""document.addEventListener('click', event => {
          const link = event.target.closest('.card a[href^="tel:"], .card a[href^="mailto:"]');
          if (!link) return;
          link.dataset.defaultAllowed = String(!event.defaultPrevented);
          event.preventDefault(); // keep this QA session from launching external apps
        });""")
        for contact in ("+351 (210) 000-000", "equipa+obra@example.test"):
            link = card.get_by_role("link", name=contact, exact=True)
            link.tap() if mobile else link.click()
            expect(link).to_have_attribute("data-default-allowed", "true")
            expect(ticket).not_to_be_visible()
        toggle = page.get_by_role("switch", name="Modo noturno")
        expect(toggle).not_to_be_checked()
        toggle.tap() if mobile else toggle.press("Space")
        expect(toggle).to_be_checked()
        assert (
            page.locator("html").evaluate("el => getComputedStyle(el).colorScheme")
            == "dark"
        )
        page.reload()
        expect(toggle).to_be_checked()
        expect(chips).to_have_text(["Prioridade", "Visita"])
        screenshot(page, f"labels-escuro-{width}.png")
        assert_chip_contrast(chips)
        opener.tap() if mobile else opener.click()
        tickets_labels = ticket.get_by_role("group", name="Labels", exact=True)
        expect(
            tickets_labels.get_by_role("checkbox", name="Prioridade")
        ).to_be_checked()
        tickets_labels.scroll_into_view_if_needed()
        assert_chip_contrast(tickets_labels.locator("label.label-chip"))
        screenshot(page, f"ticket-labels-escuro-{width}.png")
        ticket.get_by_role("checkbox", name="Visita").uncheck()
        ticket.get_by_role("button", name="Guardar").click()
        expect(ticket.get_by_role("checkbox", name="Visita")).not_to_be_checked()
        ticket.get_by_role("button", name="Fechar ficha").click()
        page.reload()
        expect(chips).to_have_text(["Prioridade"])
        page.get_by_role("link", name="Comparar", exact=True).click()
        expect(toggle).to_be_checked()
        expect(page.get_by_role("heading", name="Comparar orçamentos")).to_be_visible()
        screenshot(page, f"comparacao-escuro-{width}.png")
        assert not errors


def assert_chip_contrast(chips):
    ratios = chips.evaluate_all("""elements => elements.map(el => {
      const style = getComputedStyle(el);
      const luminance = color => color.match(/\\d+/g).slice(0, 3).map(Number)
        .map(n => n / 255).map(n => n <= 0.04045 ? n / 12.92 : ((n + 0.055) / 1.055) ** 2.4)
        .reduce((sum, n, i) => sum + n * [0.2126, 0.7152, 0.0722][i], 0);
      const values = [luminance(style.color), luminance(style.backgroundColor)];
      return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
    })""")
    assert ratios and all(ratio >= 4.5 for ratio in ratios), ratios


def test_racius_invalid_url_keeps_manual_creation_in_dark_mode(browser, app):
    with browser.new_context(
        viewport={"width": 390, "height": 844}, color_scheme="dark", locale="pt-PT"
    ) as context:
        page = context.new_page()
        page.goto(app + "/empreiteiros/novo/")
        expect(page.get_by_role("switch")).to_be_checked()
        page.get_by_text("Criar por link Racius", exact=True).click()
        page.get_by_label("Link da ficha Racius").fill("https://other.invalid/empresa/")
        with page.expect_response("**/novo/racius/") as rejected:
            page.get_by_role("button", name="Carregar dados").click()
        assert rejected.value.status == 422
        expect(page.get_by_text("Use o endereço HTTPS", exact=False)).to_be_visible()
        assert page.evaluate(
            "document.documentElement.scrollWidth <= window.innerWidth"
        )
        screenshot(page, "racius-falha-escuro-390.png")
        page.get_by_label("Nome / empresa").fill("Empresa adicionada manualmente")
        page.get_by_role("button", name="Criar empreiteiro").click()
        expect(
            page.get_by_role("heading", name="Empresa adicionada manualmente")
        ).to_be_visible()
        expect(page.get_by_role("switch")).to_be_checked()
