import gzip
import sqlite3

from django.core.management import call_command


def test_backup_db_local_creates_readable_copy_and_prunes(tmp_path, settings):
    source = tmp_path / "source.sqlite3"
    con = sqlite3.connect(source)
    con.execute("create table t (v text)")
    con.execute("insert into t values ('croisic')")
    con.commit()
    con.close()
    settings.DATABASES = {
        **settings.DATABASES,
        "default": {**settings.DATABASES["default"], "NAME": str(source)},
    }
    out = tmp_path / "backups"
    out.mkdir()
    for i in range(3):
        (out / f"db-2020-01-0{i + 1}_0000.sqlite3.gz").write_bytes(b"old")

    call_command("backup_db", local=str(out), keep=2)

    files = sorted(out.glob("db-*.sqlite3.gz"))
    assert len(files) == 2
    restored = tmp_path / "restored.sqlite3"
    restored.write_bytes(gzip.decompress(files[-1].read_bytes()))
    assert sqlite3.connect(restored).execute("select v from t").fetchone() == ("croisic",)
