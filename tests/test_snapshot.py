import subprocess
import sys

import pytest
from django.db import connection

from contractors.models import Contractor


@pytest.mark.django_db(transaction=True)
def test_snapshot_contains_only_committed_rows(tmp_path):
    from scripts.ops import make_snapshot, verify_snapshot

    Contractor.objects.create(name="Antes", price_cents=0)
    source = connection.settings_dict["NAME"]
    backup = make_snapshot(source, tmp_path, "a" * 40)
    verify_snapshot(backup)
    Contractor.objects.create(name="Depois", price_cents=None)
    result = subprocess.check_output(
        [
            sys.executable,
            "-c",
            "import sqlite3,sys; print(sqlite3.connect(sys.argv[1]).execute('SELECT name,price_cents FROM contractors_contractor').fetchall())",
            str(backup / "obra.sqlite3"),
        ],
        text=True,
    )
    assert result.strip() == "[('Antes', 0)]"
    with (backup / "obra.sqlite3").open("ab") as stream:
        stream.write(b"corrupt fixture")
    with pytest.raises(ValueError, match="Checksum"):
        verify_snapshot(backup)
