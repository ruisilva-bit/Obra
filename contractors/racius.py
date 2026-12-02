import io
import ipaddress
import json
import re
import socket
import ssl
from html.parser import HTMLParser
from http.client import HTTPException, HTTPResponse, HTTPSConnection
from queue import Empty, SimpleQueue
from threading import BoundedSemaphore, Thread, Timer
from time import monotonic

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from .models import dial_number

HOST = "www.racius.com"
ORIGIN = f"https://{HOST}"
COMPANY_URL = re.compile(
    r"https://www\.racius\.com(?::443)?(/[a-z0-9]+(?:-[a-z0-9]+)*)/?"
)
MAX_BYTES = 512 * 1024
MAX_HTTP_BYTES = MAX_BYTES + 64 * 1024
TIMEOUT = 6
DNS_SLOTS = BoundedSemaphore(2)
GLOBAL_IPV6 = ipaddress.IPv6Network("2000::/3")
NIF = re.compile(r"\A[0-9]{9}\Z")
INVALID_TEXT = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")


class RaciusError(ValueError):
    pass


def canonical_url(value):
    match = COMPANY_URL.fullmatch(value) if len(value) <= 250 else None
    if not match:
        raise RaciusError(
            "Use o endereço HTTPS de uma ficha em www.racius.com, sem parâmetros."
        )
    return f"{ORIGIN}{match[1]}/"


def remaining(deadline):
    seconds = deadline - monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def public_address(ip):
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        return False
    if ip.version == 6:
        return ip in GLOBAL_IPV6 and not (ip.teredo or ip.sixtofour or ip.scope_id)
    return True


def resolve_public(deadline):
    if not DNS_SLOTS.acquire(blocking=False):
        raise RaciusError(
            "A consulta à Racius está ocupada. Tente de novo ou preencha manualmente."
        )
    result = SimpleQueue()

    def lookup():
        try:
            result.put(socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM))
        except OSError as error:
            result.put(error)
        finally:
            DNS_SLOTS.release()

    worker = Thread(target=lookup, daemon=True)
    try:
        worker.start()
    except RuntimeError as error:
        DNS_SLOTS.release()
        raise RaciusError("Não foi possível iniciar a consulta à Racius.") from error
    try:
        addresses = result.get(timeout=remaining(deadline))
    except Empty as error:
        raise TimeoutError from error
    if isinstance(addresses, OSError):
        raise addresses
    public = []
    for family, _, _, _, address in addresses:
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise RaciusError("O destino devolvido pela Racius não é permitido.")
        ip = ipaddress.ip_address(address[0])
        if not public_address(ip) or (family == socket.AF_INET6 and address[3]):
            raise RaciusError("O destino devolvido pela Racius não é permitido.")
        public.append((family, address))
    if not public:
        raise RaciusError("Não foi possível resolver o endereço da Racius.")
    return next((entry for entry in public if entry[0] == socket.AF_INET), public[0])


def abort_socket(connection):
    try:
        socket.socket.shutdown(connection, socket.SHUT_RDWR)
    except OSError:
        pass


class BoundedHTTPStream(io.RawIOBase):
    def __init__(self, connection, deadline):
        super().__init__()
        self.connection = connection
        self.deadline = deadline
        self.budget = MAX_HTTP_BYTES

    def makefile(self, mode):
        return io.BufferedReader(self)

    def readable(self):
        return True

    def readinto(self, buffer):
        remaining(self.deadline)
        if not self.budget:
            raise RaciusError("A resposta HTTP da Racius excede o tamanho permitido.")
        received = self.connection.recv_into(buffer, min(len(buffer), self.budget))
        self.budget -= received
        return received


def read_html(response):
    if 300 <= response.status < 400:
        raise RaciusError(
            "A Racius redirecionou o pedido. Use o link final da ficha ou preencha manualmente."
        )
    if response.status != 200:
        raise RaciusError(
            f"A Racius não disponibilizou a ficha (HTTP {response.status})."
        )
    if (
        response.headers.get_content_type() != "text/html"
        or response.headers.get("Content-Disposition")
        or response.headers.get("Content-Encoding", "identity").lower() != "identity"
    ):
        raise RaciusError("A Racius não devolveu uma página HTML pública.")
    if response.length is not None and response.length > MAX_BYTES:
        raise RaciusError("A página da Racius excede o tamanho permitido.")
    body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise RaciusError("A página da Racius excede o tamanho permitido.")
    if response.length not in (None, 0):
        raise RaciusError("A resposta da Racius ficou incompleta.")
    charset = (response.headers.get_content_charset() or "utf-8").lower()
    if charset not in {"utf-8", "utf8", "iso-8859-1", "windows-1252"}:
        raise RaciusError("A página da Racius usa uma codificação não suportada.")
    return body.decode(charset, errors="replace")


def request_html(path, endpoint, deadline):
    family, address = endpoint
    context = ssl.create_default_context()
    with socket.socket(family, socket.SOCK_STREAM) as raw:
        raw.settimeout(remaining(deadline))
        # Connect to the checked numeric address; do not resolve a second time.
        raw.connect(address)
        with context.wrap_socket(
            raw, server_hostname=HOST, do_handshake_on_connect=False
        ) as tls:
            tls.settimeout(remaining(deadline))
            timer = Timer(remaining(deadline), abort_socket, args=(tls,))
            timer.daemon = True
            timer.start()
            try:
                tls.do_handshake()
                connection = HTTPSConnection(HOST, context=context)
                connection.auto_open = False
                connection.sock = tls
                connection.request(
                    "GET",
                    path,
                    headers={
                        "Accept": "text/html",
                        "Connection": "close",
                        "User-Agent": "Obra (public company profile import)",
                    },
                )
                # Bound bytes before the HTTP parser sees status, headers or chunks.
                with HTTPResponse(BoundedHTTPStream(tls, deadline)) as response:
                    response.begin()
                    html = read_html(response)
                remaining(deadline)
                return html
            finally:
                timer.cancel()


def fetch_company(value):
    url = canonical_url(value)
    deadline = monotonic() + TIMEOUT
    try:
        html = request_html(
            url.removeprefix(ORIGIN), resolve_public(deadline), deadline
        )
        return {**parse_company(html, deadline=deadline), "source_url": url}
    except (OSError, HTTPException) as error:
        if isinstance(error, TimeoutError) or monotonic() >= deadline:
            raise RaciusError(
                "A Racius não respondeu a tempo. Tente de novo ou preencha manualmente."
            ) from error
        raise RaciusError(
            "Não foi possível ligar à Racius. Pode preencher a ficha manualmente."
        ) from error


def text(value, limit):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return value if len(value) <= limit and not INVALID_TEXT.search(value) else ""


class CompanyPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts = []
        self.rows = []
        self.script = self.row = self.paragraph = None
        self.in_details = False
        self.detail_sections = 0
        self.in_header = False
        self.heading = None
        self.names = []
        self.tax_ids = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        classes = (attributes.get("class") or "").split()
        if tag == "script" and attributes.get("type") == "application/ld+json":
            self.script = []
        elif tag == "section" and "company__header" in classes:
            self.in_header = True
        elif self.in_header and (
            (tag == "h1" and "company__name" in classes)
            or (tag == "h3" and "company-info__data" in classes)
        ):
            self.heading = (tag, [])
        elif tag == "main" and attributes.get("id") == "detail":
            self.in_details = True
            self.detail_sections += 1
        elif tag == "li" and self.in_details and "detail__detail" in classes:
            self.row = []
            self.paragraph = None
        elif tag == "p" and self.row is not None:
            if "detail__key-info" in classes or "t--d-blue" in classes:
                self.paragraph = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)
        elif self.paragraph is not None:
            self.paragraph.append(data)
        elif self.heading is not None:
            self.heading[1].append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            self.scripts.append("".join(self.script))
            self.script = None
        elif tag == "p" and self.row is not None and self.paragraph is not None:
            self.row.append(text("".join(self.paragraph), 300))
            self.paragraph = None
        elif tag == "li" and self.row is not None:
            self.rows.append(self.row)
            self.row = self.paragraph = None
        elif tag == "main":
            self.in_details = False
            self.row = self.paragraph = None
        elif self.heading is not None and tag == self.heading[0]:
            destination = self.names if tag == "h1" else self.tax_ids
            destination.append(text("".join(self.heading[1]), 180))
            self.heading = None
        elif tag == "section" and self.in_header:
            self.in_header = False
            self.heading = None

    def corporation(self):
        company = None
        for script in self.scripts:
            try:
                value = json.loads(script)
            except (ValueError, RecursionError):
                continue
            if isinstance(value, dict) and value.get("@type") in (
                "Corporation",
                "Organization",
            ):
                name = text(value.get("name"), 180)
                nif = text(value.get("taxID") or value.get("vatID"), 9)
                if name and NIF.fullmatch(nif):
                    if company is not None:
                        raise RaciusError(
                            "A página da Racius contém várias fichas possíveis."
                        )
                    company = value, name, nif
        if company is None:
            raise RaciusError(
                "Não foi possível identificar uma ficha de empresa na Racius."
            )
        return company

    def labelled_row(self, *labels):
        rows = [
            row[1:]
            for row in self.rows
            if len(row) >= 2 and row[0].casefold() in labels
        ]
        return rows[0] if self.detail_sections == len(rows) == 1 else []


def parse_company(html, *, deadline=None):
    deadline = deadline if deadline is not None else monotonic() + TIMEOUT
    page = CompanyPage()
    try:
        for offset in range(0, len(html), 16 * 1024):
            remaining(deadline)
            page.feed(html[offset : offset + 16 * 1024])
        page.close()
    except (ValueError, AssertionError, RecursionError) as error:
        raise RaciusError(
            "Não foi possível ler a estrutura da página da Racius."
        ) from error
    company, name, nif = page.corporation()
    address = company.get("address")
    address = address if isinstance(address, dict) else {}
    locality = text(address.get("addressLocality"), 180)
    street = text(address.get("streetAddress"), 260)
    full_address = (
        " ".join(filter(None, (street, text(address.get("postalCode"), 16), locality)))
        if street
        else ""
    )
    # The visible profile may distinguish municipality from district. Cross-check
    # both identities and the structured address before using that refinement.
    visible_address = page.labelled_row("morada")
    if (
        len(visible_address) > 1
        and full_address
        and visible_address[0] == full_address
        and page.names == [name]
        and page.tax_ids == [nif]
    ):
        locality = text(visible_address[1], 180) or locality
    phone = text(company.get("telephone"), 80)
    email = text(company.get("email"), 254)
    try:
        validate_email(email)
    except ValidationError:
        email = ""
    remaining(deadline)
    return {
        "name": name,
        "nif": nif,
        "address": text(full_address, 300),
        "locality": locality,
        "phone": phone if dial_number(phone) else "",
        "email": email,
    }
