import argparse
import fcntl
import grp
import hashlib
import io
import ipaddress
import json
import os
import platform
import pwd
import re
import secrets
import shutil
import socket
import sqlite3
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, build_opener

REPO = Path(__file__).resolve().parents[1]
INSTALL = Path("/opt/obra")
RELEASES = INSTALL / "releases"
CURRENT = INSTALL / "current"
CONFIG = Path("/etc/obra")
ENV_FILE = CONFIG / "obra.env"
MAINTENANCE = CONFIG / "maintenance"
DATA = Path("/var/lib/obra")
DATABASE = DATA / "obra.sqlite3"
BACKUPS = Path("/var/backups/obra")
UNIT = Path("/etc/systemd/system/obra.service")
LOCK = Path("/run/lock/obra-ops.lock")
SERVICE = "obra.service"
USER = "obra"
SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"
SHA = re.compile(r"[0-9a-f]{40}")
LAN = tuple(
    ipaddress.IPv4Network(cidr)
    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
ENV_KEYS = {
    "OBRA_BIND",
    "OBRA_PORT",
    "OBRA_ORIGIN",
    "OBRA_CLIENT_NET",
    "OBRA_DB_PATH",
    "OBRA_SECRET_KEY",
    "OBRA_SETTINGS",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_sha(value):
    require(
        isinstance(value, str) and SHA.fullmatch(value),
        "Indique o SHA Git completo (40 carateres).",
    )
    return value


def quote_origin(address, port):
    return f"http://{address}:{port}"


def check_endpoint(address, port):
    ip = ipaddress.IPv4Address(address)
    require(
        ip == ipaddress.IPv4Address("127.0.0.1") or any(ip in net for net in LAN),
        "Use 127.0.0.1 ou um endereço IPv4 LAN privado explícito.",
    )
    require(1024 <= port <= 65535, "Escolha uma porta entre 1024 e 65535.")
    return str(ip)


def sync_directory(path):
    with closing_fd(os.open(path, os.O_RDONLY | os.O_DIRECTORY)) as fd:
        os.fsync(fd)


@contextmanager
def closing_fd(fd):
    try:
        yield fd
    finally:
        os.close(fd)


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_database(path):
    return sqlite3.connect(
        Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5
    )


def schema(db):
    objects = db.execute(
        "SELECT type, name, tbl_name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY 1, 2"
    ).fetchall()
    migrations = db.execute(
        "SELECT app, name FROM django_migrations ORDER BY 1, 2"
    ).fetchall()
    db.execute(
        "SELECT id, version, price_cents FROM contractors_contractor LIMIT 1"
    ).fetchall()
    return hashlib.sha256(
        json.dumps([objects, migrations], separators=(",", ":")).encode()
    ).hexdigest()


def validate_database(path):
    with closing(read_database(path)) as db:
        require(
            db.execute("PRAGMA integrity_check").fetchall() == [("ok",)],
            "SQLite integrity_check falhou.",
        )
        require(
            not db.execute("PRAGMA foreign_key_check").fetchall(),
            "SQLite foreign_key_check falhou.",
        )
        return schema(db)


def make_snapshot(source, backups, release):
    checked_sha(release)
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(8)
    with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=backups) as staging:
        stage = Path(staging)
        target = stage / "obra.sqlite3"
        target.touch(mode=0o600, exist_ok=False)
        with (
            closing(read_database(source)) as live,
            closing(sqlite3.connect(target)) as copy,
        ):
            live.backup(copy)
        fingerprint = validate_database(target)
        with target.open("rb") as stream:
            os.fsync(stream.fileno())
        metadata = {
            "release": release,
            "sha256": checksum(target),
            "schema": fingerprint,
        }
        with (stage / "manifest.json").open("x", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), 0o600)
            json.dump(metadata, stream, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        sync_directory(stage)
        parent = backups / name
        parent.mkdir(mode=0o700, exist_ok=False)
        result = parent / "snapshot"
        os.rename(stage, result)
        sync_directory(parent)
        sync_directory(backups)
    return result


def verify_snapshot(directory):
    target = directory / "obra.sqlite3"
    manifest = directory / "manifest.json"
    for path in (target, manifest):
        require(
            path.is_file() and not path.is_symlink(),
            "Snapshot incompleto ou caminho inválido.",
        )
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    require(
        isinstance(metadata, dict) and set(metadata) == {"release", "sha256", "schema"},
        "Manifesto de backup inválido.",
    )
    checked_sha(metadata["release"])
    require(
        checksum(target) == metadata["sha256"], "Checksum do backup não corresponde."
    )
    require(
        validate_database(target) == metadata["schema"],
        "Schema do backup não corresponde ao manifesto.",
    )
    return metadata


def run(*command, user=None, cwd="/", env=None, capture=False, text=True):
    environment = {
        "PATH": SYSTEM_PATH,
        "LANG": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if user:
        environment["HOME"] = pwd.getpwnam(user).pw_dir
        command = ("runuser", "-u", user, "--", *command)
    if env:
        environment.update(env)
    return subprocess.run(
        command, cwd=cwd, env=environment, check=True, capture_output=capture, text=text
    ).stdout


def root_directory(path, mode=0o755, *, uid=0, gid=0, create=False):
    if create:
        path.mkdir(mode=mode, exist_ok=True)
        os.chown(path, uid, gid, follow_symlinks=False)
        path.chmod(mode, follow_symlinks=False)
    info = path.lstat()
    require(
        stat.S_ISDIR(info.st_mode)
        and info.st_uid == uid
        and info.st_gid == gid
        and stat.S_IMODE(info.st_mode) == mode,
        f"Dono, tipo ou permissões inesperados: {path}",
    )


def write_atomic(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staged = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), mode)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(staged, path)
            sync_directory(path.parent)
        finally:
            staged.unlink(missing_ok=True)


def account():
    user = pwd.getpwnam(USER)
    group = grp.getgrnam(USER)
    require(
        user.pw_uid != 0
        and user.pw_gid == group.gr_gid
        and user.pw_dir == str(DATA)
        and user.pw_shell == "/usr/sbin/nologin"
        and not group.gr_mem,
        "Conta obra não corresponde ao serviço.",
    )
    return user


def config():
    stat_result = ENV_FILE.lstat()
    require(
        stat.S_ISREG(stat_result.st_mode)
        and stat_result.st_uid == 0
        and stat.S_IMODE(stat_result.st_mode) == 0o600,
        "Permissões inesperadas em obra.env.",
    )
    settings = dict(line.split("=", 1) for line in ENV_FILE.read_text().splitlines())
    require(set(settings) == ENV_KEYS, "Campos inesperados em obra.env.")
    port = int(settings["OBRA_PORT"])
    address = check_endpoint(settings["OBRA_BIND"], port)
    net = ipaddress.IPv4Network(settings["OBRA_CLIENT_NET"])
    require(
        ipaddress.IPv4Address(address) in net
        and (
            net == ipaddress.IPv4Network("127.0.0.0/8")
            or any(net.subnet_of(private) for private in LAN)
        ),
        "Sub-rede inválida em obra.env.",
    )
    require(
        settings["OBRA_ORIGIN"] == quote_origin(address, port)
        and settings["OBRA_DB_PATH"] == str(DATABASE)
        and settings["OBRA_SETTINGS"] == "production"
        and re.fullmatch(r"[A-Za-z0-9_-]{48,}", settings["OBRA_SECRET_KEY"]),
        "Configuração inconsistente em obra.env.",
    )
    return settings


def initialize(install_address, port, client_net):
    for path in (INSTALL, CONFIG, DATA, BACKUPS, UNIT):
        require(
            not os.path.lexists(path),
            f"Já existe {path}; não será adotado automaticamente.",
        )
    require(
        not any(entry.pw_name == USER for entry in pwd.getpwall())
        and not any(entry.gr_name == USER for entry in grp.getgrall()),
        "Conta ou grupo obra já existe; instalação abortada.",
    )
    run(
        "useradd",
        "--system",
        "--user-group",
        "--home-dir",
        DATA,
        "--no-create-home",
        "--shell",
        "/usr/sbin/nologin",
        USER,
    )
    user = account()
    root_directory(INSTALL, create=True)
    root_directory(RELEASES, create=True)
    root_directory(CONFIG, 0o750, gid=user.pw_gid, create=True)
    root_directory(DATA, 0o700, uid=user.pw_uid, gid=user.pw_gid, create=True)
    root_directory(BACKUPS, 0o700, create=True)
    settings = {
        "OBRA_BIND": install_address,
        "OBRA_PORT": str(port),
        "OBRA_ORIGIN": quote_origin(install_address, port),
        "OBRA_CLIENT_NET": str(client_net),
        "OBRA_DB_PATH": str(DATABASE),
        "OBRA_SECRET_KEY": secrets.token_urlsafe(48),
        "OBRA_SETTINGS": "production",
    }
    write_atomic(
        ENV_FILE,
        "".join(f"{key}={value}\n" for key, value in settings.items()).encode(),
        0o600,
    )
    return settings


def installed():
    user = account()
    root_directory(INSTALL)
    root_directory(RELEASES)
    root_directory(CONFIG, 0o750, gid=user.pw_gid)
    root_directory(DATA, 0o700, uid=user.pw_uid, gid=user.pw_gid)
    root_directory(BACKUPS, 0o700)
    return config()


def active_release():
    require(CURRENT.is_symlink(), "Não existe release ativa.")
    release = CURRENT.resolve(strict=True)
    require(release.parent == RELEASES, "Link current inválido.")
    checked_sha(release.name)
    root_directory(release)
    return release


def git_operator():
    operator = os.environ.get("SUDO_USER", "")
    uid = os.environ.get("SUDO_UID", "")
    require(
        operator
        and uid.isdecimal()
        and pwd.getpwnam(operator).pw_uid == int(uid) != 0
        and REPO.stat().st_uid == int(uid),
        "Execute com sudo a partir de um clone pertencente ao operador não-root.",
    )
    return operator


def deploy_check(release, settings, *args):
    return run(
        release / ".venv/bin/python",
        "manage.py",
        *args,
        cwd=release,
        user=USER,
        env=settings,
    )


def prepare(revision):
    operator = git_operator()
    checked_sha(revision)
    destination = RELEASES / revision
    if destination.exists():
        root_directory(destination)
        require(
            (destination / ".sealed").is_file(), "Release existente não está selada."
        )
        return destination
    resolved = run(
        "git",
        "-C",
        REPO,
        "rev-parse",
        "--verify",
        revision + "^{commit}",
        user=operator,
        capture=True,
    ).strip()
    require(resolved == revision, "O SHA não é um commit neste clone.")
    archive = run(
        "git",
        "-C",
        REPO,
        "archive",
        "--format=tar",
        revision,
        user=operator,
        capture=True,
        text=False,
    )
    build_settings = {
        "OBRA_SETTINGS": "production",
        "OBRA_ORIGIN": "http://127.0.0.1:8080",
        "OBRA_SECRET_KEY": secrets.token_urlsafe(48),
        "OBRA_DB_PATH": "/dev/null",
        "PIP_CONFIG_FILE": "/dev/null",
        "PIP_NO_CACHE_DIR": "1",
    }
    with tempfile.TemporaryDirectory(prefix=".build-", dir=RELEASES) as tmp:
        stage = Path(tmp)
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as data:
            unit = data.extractfile("deploy/systemd/obra.service").read()
            require(
                all(member.isfile() or member.isdir() for member in data.getmembers()),
                "O commit contém entradas não suportadas no arquivo.",
            )
            data.extractall(stage, filter="data")
        run("chown", "-hR", f"{operator}:", stage)
        run(
            "/usr/bin/python3",
            "-m",
            "venv",
            "--copies",
            ".venv",
            user=operator,
            cwd=stage,
        )
        python = stage / ".venv/bin/python"
        run(
            python,
            "-m",
            "pip",
            "--disable-pip-version-check",
            "install",
            "--only-binary=:all:",
            "--require-hashes",
            "-r",
            "requirements/runtime.lock",
            user=operator,
            cwd=stage,
            env=build_settings,
        )
        run(
            python,
            "manage.py",
            "collectstatic",
            "--noinput",
            user=operator,
            cwd=stage,
            env=build_settings,
        )
        run(
            python,
            "manage.py",
            "check",
            "--deploy",
            user=operator,
            cwd=stage,
            env=build_settings,
        )
        run("chown", "-hR", "root:root", stage)
        run("chmod", "-R", "a+rX,go-w", stage)
        stage.chmod(0o755)
        write_atomic(stage / ".approved-unit", unit, 0o644)
        write_atomic(stage / ".sealed", b"sealed\n", 0o644)
        os.rename(stage, destination)
        sync_directory(RELEASES)
    return destination


def point_release(release):
    temp_link = INSTALL / (".current-" + secrets.token_hex(8))
    temp_link.symlink_to(release)
    try:
        os.replace(temp_link, CURRENT)
        sync_directory(INSTALL)
    finally:
        temp_link.unlink(missing_ok=True)
    write_atomic(UNIT, (release / ".approved-unit").read_bytes(), 0o644)
    run("systemd-analyze", "verify", UNIT)
    run("systemctl", "daemon-reload")


def readiness(settings):
    open_url = build_opener(ProxyHandler({})).open
    origin = settings["OBRA_ORIGIN"]
    url = origin + "/healthz"
    for _ in range(40):
        try:
            with open_url(url, timeout=0.5) as response:
                if response.status == 200 and response.read(64) == b"ok\n":
                    break
        except (URLError, TimeoutError, OSError):
            pass
        time.sleep(0.25)
    else:
        raise ValueError(f"Readiness falhou: {url}")
    with open_url(origin + "/", timeout=3) as response:
        require(
            response.status == 200 and b"Empreiteiros" in response.read(1024 * 1024),
            "A leitura do quadro falhou.",
        )
    run("systemctl", "is-active", SERVICE)


def client_network(address):
    if address == "127.0.0.1":
        return ipaddress.IPv4Network("127.0.0.0/8")
    interfaces = json.loads(run("ip", "-j", "-4", "address", "show", capture=True))
    networks = {
        ipaddress.IPv4Interface(f"{address}/{info['prefixlen']}").network
        for interface in interfaces
        for info in interface.get("addr_info", [])
        if info.get("local") == address
    }
    require(
        len(networks) == 1,
        "Não foi possível determinar uma única sub-rede da interface.",
    )
    network = networks.pop()
    require(
        any(network.subnet_of(private) for private in LAN),
        "A sub-rede não está limitada a um intervalo IPv4 privado.",
    )
    return network


def check_listen(address, port):
    interfaces = json.loads(run("ip", "-j", "-4", "address", "show", capture=True))
    require(
        any(
            info.get("local") == address
            for interface in interfaces
            for info in interface.get("addr_info", [])
        ),
        "O endereço não está atribuído a uma interface local.",
    )
    with socket.socket() as sock:
        try:
            sock.bind((address, port))
        except OSError as error:
            raise ValueError(
                f"Não foi possível reservar {address}:{port}: {error.strerror}"
            ) from error


def report(settings):
    print(f"Release: {active_release().name}")
    print(f"URL: {settings['OBRA_ORIGIN']}/")
    print("Estado: systemctl status obra.service --no-pager")
    print("Logs: sudo journalctl -u obra.service -n 50 --no-pager")
    print("Diagnóstico: sudo bash scripts/diagnose.sh")


@contextmanager
def maintenance():
    require(
        not MAINTENANCE.exists(),
        "Já existe manutenção pendente. Consulte o guia de recuperação.",
    )
    write_atomic(MAINTENANCE, b"maintenance\n", 0o644)
    try:
        yield
    except BaseException:
        print(
            "Operação interrompida. A barreira de escrita continua ativa; consulte docs/operations.md.",
            file=sys.stderr,
        )
        raise
    else:
        MAINTENANCE.unlink()
        sync_directory(CONFIG)


def stop():
    run("systemctl", "stop", SERVICE)
    output = run(
        "systemctl",
        "show",
        SERVICE,
        "-p",
        "ActiveState",
        "-p",
        "MainPID",
        "-p",
        "ControlPID",
        "-p",
        "ControlGroup",
        capture=True,
    )
    state = dict(line.split("=", 1) for line in output.splitlines())
    require(
        state["ActiveState"] in {"inactive", "failed"}
        and state["MainPID"] == state["ControlPID"] == "0",
        "O serviço não ficou parado.",
    )
    if state["ControlGroup"]:
        group = (
            Path("/sys/fs/cgroup") / state["ControlGroup"].lstrip("/") / "cgroup.events"
        )
        require(
            not group.exists() or "populated 0" in group.read_text().splitlines(),
            "O cgroup ainda contém processos.",
        )
    if state["ActiveState"] == "failed":
        run("systemctl", "reset-failed", SERVICE)


def attest_schema(release):
    fingerprint = validate_database(DATABASE)
    record = release / ".schema"
    if record.exists():
        require(
            record.read_text().strip() == fingerprint,
            "Schema inesperado para esta release.",
        )
    else:
        write_atomic(record, (fingerprint + "\n").encode(), 0o644)


def require_schema(release, fingerprint):
    record = release / ".schema"
    require(
        record.is_file() and record.read_text().strip() == fingerprint,
        "Schema incompatível com a release de destino.",
    )


def install(args):
    git_operator()
    checked_sha(args.ref)
    address = check_endpoint(args.bind, args.port)
    if ENV_FILE.exists():
        settings = installed()
        require(
            settings["OBRA_BIND"] == address
            and int(settings["OBRA_PORT"]) == args.port
            and not MAINTENANCE.exists(),
            "Instalação existente diferente ou incompleta. Use o guia de operação.",
        )
        if CURRENT.is_symlink():
            require(
                active_release().name == args.ref, "Release diferente. Use update.sh."
            )
            readiness(settings)
            run("systemctl", "is-enabled", SERVICE)
            report(settings)
            return
        require(
            not os.path.lexists(CURRENT)
            and not os.path.lexists(UNIT)
            and not os.path.lexists(DATABASE),
            "Instalação inicial incompleta; não será sobrescrita.",
        )
        check_listen(address, args.port)
    else:
        check_listen(address, args.port)
        settings = initialize(address, args.port, client_network(address))
    release = prepare(args.ref)
    with maintenance():
        deploy_check(release, settings, "migrate", "--noinput")
        attest_schema(release)
        point_release(release)
        run("systemctl", "start", SERVICE)
        readiness(settings)
        run("systemctl", "enable", SERVICE)
        run("systemctl", "is-enabled", SERVICE)
    report(settings)


def update(args):
    settings = installed()
    require(not MAINTENANCE.exists(), "Já existe manutenção pendente.")
    previous = active_release()
    if checked_sha(args.ref) == previous.name:
        readiness(settings)
        report(settings)
        return
    release = prepare(args.ref)
    with maintenance():
        print("Fase: parar o serviço e guardar o par anterior.", flush=True)
        stop()
        require_schema(previous, validate_database(DATABASE))
        backup = make_snapshot(DATABASE, BACKUPS, previous.name)
        print(f"Backup pré-migração: {backup}", flush=True)
        print("Fase: migrar e validar a base de dados.", flush=True)
        deploy_check(release, settings, "migrate", "--noinput")
        attest_schema(release)
        print("Fase: ativar a release e verificar leitura.", flush=True)
        point_release(release)
        run("systemctl", "start", SERVICE)
        readiness(settings)
    report(settings)


def backup(_args):
    installed()
    require(not MAINTENANCE.exists(), "Já existe manutenção pendente.")
    release = active_release()
    require_schema(release, validate_database(DATABASE))
    print(make_snapshot(DATABASE, BACKUPS, release.name))


def replace_database(source):
    for suffix in ("-journal", "-wal", "-shm"):
        require(
            not (DATA / (DATABASE.name + suffix)).exists(),
            "SQLite tem ficheiros auxiliares. Não serão removidos automaticamente.",
        )
    user = account()
    with tempfile.NamedTemporaryFile(dir=DATA, delete=False) as stream:
        stage = Path(stream.name)
        try:
            with source.open("rb") as original:
                shutil.copyfileobj(original, stream)
            stream.flush()
            os.fchown(stream.fileno(), user.pw_uid, user.pw_gid)
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
            validate_database(stage)
            os.replace(stage, DATABASE)
            sync_directory(DATA)
        finally:
            stage.unlink(missing_ok=True)


def restore(args):
    settings = installed()
    directory = Path(args.file).resolve(strict=True)
    require(
        directory.parent.parent == BACKUPS and directory.name == "snapshot",
        "Use um diretório snapshot de /var/backups/obra.",
    )
    metadata = verify_snapshot(directory)
    previous = active_release()
    release = previous
    if args.pair:
        release = RELEASES / metadata["release"]
        root_directory(release)
        require((release / ".sealed").is_file(), "Release emparelhada indisponível.")
    elif validate_database(DATABASE) != metadata["schema"]:
        raise ValueError(
            "Schema incompatível. Consulte o restauro emparelhado com --pair."
        )
    require_schema(release, metadata["schema"])
    require(
        not MAINTENANCE.exists() or (args.recover and args.pair),
        "Já existe manutenção pendente; use o modo de recuperação documentado.",
    )
    if args.recover:
        require(
            args.pair and MAINTENANCE.is_file(),
            "--recover exige --pair e manutenção pendente.",
        )
    print(f"Restauro: {directory}; release de destino: {release.name}.", flush=True)
    if not args.yes:
        require(
            sys.stdin.isatty()
            and input("Escreva RESTAURAR para continuar: ") == "RESTAURAR",
            "Restauro não confirmado.",
        )
    if args.recover:
        # Keep the pre-existing barrier in place throughout recovery.
        restore_stopped(settings, directory, release, previous, recovering=True)
        MAINTENANCE.unlink()
        sync_directory(CONFIG)
    else:
        with maintenance():
            restore_stopped(settings, directory, release, previous)
    report(settings)


def preserve_failed_database(database, backups):
    name = (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        + "-recovery-"
        + secrets.token_hex(8)
    )
    archive = backups / name
    archive.mkdir(mode=0o700)
    manifests = {}
    for suffix in ("", "-journal", "-wal", "-shm"):
        source = database.with_name(database.name + suffix)
        if not os.path.lexists(source):
            continue
        target = archive / source.name
        with closing_fd(
            os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        ) as fd:
            require(
                stat.S_ISREG(os.fstat(fd).st_mode),
                "Ficheiro SQLite não regular; preservação interrompida.",
            )
            with os.fdopen(os.dup(fd), "rb") as original, target.open("xb") as copy:
                os.fchmod(copy.fileno(), 0o600)
                shutil.copyfileobj(original, copy)
                copy.flush()
                os.fsync(copy.fileno())
        manifests[source.name] = checksum(target)
        require(
            checksum(source) == manifests[source.name],
            "Falhou a validação da cópia de recuperação.",
        )
    write_atomic(
        archive / "checksums.json", json.dumps(manifests, indent=2).encode(), 0o600
    )
    sync_directory(backups)
    return archive, manifests


def restore_stopped(settings, directory, release, previous, *, recovering=False):
    stop()
    if recovering:
        prior, archived = preserve_failed_database(DATABASE, BACKUPS)
        print(
            f"Estado pré-restauro preservado (não é snapshot validado): {prior}",
            flush=True,
        )
        for suffix in ("-journal", "-wal", "-shm"):
            sidecar = DATABASE.with_name(DATABASE.name + suffix)
            if sidecar.name in archived:
                sidecar.unlink()
        sync_directory(DATA)
    else:
        prior = make_snapshot(DATABASE, BACKUPS, previous.name)
        print(f"Backup antes de substituir a base de dados: {prior}", flush=True)
    metadata = verify_snapshot(directory)
    replace_database(directory / "obra.sqlite3")
    require(
        validate_database(DATABASE) == metadata["schema"],
        "O schema restaurado não corresponde ao snapshot.",
    )
    deploy_check(release, settings, "migrate", "--check")
    point_release(release)
    run("systemctl", "start", SERVICE)
    readiness(settings)


def diagnose(_args):
    settings = installed()
    report(settings)
    print("Manutenção:", "ativa" if MAINTENANCE.exists() else "inativa", flush=True)
    run(
        "systemctl",
        "show",
        SERVICE,
        "-p",
        "FragmentPath",
        "-p",
        "User",
        "-p",
        "MainPID",
        "-p",
        "ActiveState",
        "-p",
        "UnitFileState",
    )
    run("ss", "-ltnp", f"sport = :{settings['OBRA_PORT']}")
    readiness(settings)
    run("systemctl", "is-enabled", SERVICE)
    print("Readiness: 200 ok")


def platform_check():
    require(os.geteuid() == 0, "Execute este comando com sudo.")
    release = platform.freedesktop_os_release()
    require(
        release["ID"] == "debian"
        and release["VERSION_ID"] == "13"
        and platform.machine() == "x86_64"
        and sys.version_info[:2] == (3, 13),
        "Plataforma suportada: Debian 13 amd64, Python 3.13.",
    )
    require(
        Path("/proc/1/comm").read_text().strip() == "systemd",
        "É necessário systemd de sistema.",
    )
    for command in (
        "systemctl",
        "systemd-analyze",
        "ip",
        "ss",
        "git",
        "runuser",
        "useradd",
    ):
        require(shutil.which(command, path=SYSTEM_PATH), f"Comando em falta: {command}")


def main():
    parser = argparse.ArgumentParser(description="Operações locais da Obra")
    commands = parser.add_subparsers(dest="action", required=True)
    installer = commands.add_parser("install")
    installer.add_argument("--ref", required=True)
    installer.add_argument("--bind", default="127.0.0.1")
    installer.add_argument("--port", type=int, default=8080)
    commands.add_parser("update").add_argument("--ref", required=True)
    commands.add_parser("backup")
    restoration = commands.add_parser("restore")
    restoration.add_argument(
        "--file", required=True, help="Diretório snapshot produzido por backup.sh"
    )
    restoration.add_argument(
        "--yes", action="store_true", help="Confirmar explicitamente sem prompt"
    )
    restoration.add_argument(
        "--pair",
        action="store_true",
        help="Restaurar a release selada identificada no backup",
    )
    restoration.add_argument(
        "--recover",
        action="store_true",
        help="Manter a barreira existente até verificar a recuperação",
    )
    commands.add_parser("diagnose")
    args = parser.parse_args()
    try:
        platform_check()
        os.umask(0o077)
        with closing_fd(
            os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        ) as fd:
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode)
                and info.st_uid == 0
                and stat.S_IMODE(info.st_mode) == 0o600,
                "Lock de operações inválido.",
            )
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            {
                "install": install,
                "update": update,
                "backup": backup,
                "restore": restore,
                "diagnose": diagnose,
            }[args.action](args)
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        subprocess.CalledProcessError,
    ) as error:
        if isinstance(error, subprocess.CalledProcessError):
            # Never include arguments or environment from the child.
            print(
                f"Obra: {Path(error.cmd[0]).name} terminou com código {error.returncode}.",
                file=sys.stderr,
            )
        else:
            print(f"Obra: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
