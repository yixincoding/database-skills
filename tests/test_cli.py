import os
import fetch_ref_data as f

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "whitelist_sample.txt")

from tests.test_fetch import FakeCursor, FakeConn


class FakeConnThatFails(FakeConn):
    def __init__(self):
        super().__init__(FakeCursor(["id"], [], fail_table=True))


class FakeConnSimple(FakeConn):
    def __init__(self, rows):
        super().__init__(FakeCursor(["id", "name"], rows))


def test_list_prints_whitelist_no_env_no_db(capsys, monkeypatch):
    # Ensure no env vars / no DB needed for --list
    for k in [
        "AZURE_SQL_SERVER", "AZURE_SQL_DATABASE", "AZURE_SQL_USERNAME",
        "AZURE_SQL_PASSWORD", "AZURE_TENANT_ID",
    ]:
        monkeypatch.delenv(k, raising=False)
    rc = f.main(["--list", "--whitelist", FIX])
    out = capsys.readouterr().out
    assert rc == 0
    assert "users" in out
    assert "ref_countries" in out
    assert "big_audit_log" in out


def test_dry_run_prints_plan_no_env_no_db(capsys, monkeypatch):
    for k in [
        "AZURE_SQL_SERVER", "AZURE_SQL_DATABASE", "AZURE_SQL_USERNAME",
        "AZURE_SQL_PASSWORD", "AZURE_TENANT_ID",
    ]:
        monkeypatch.delenv(k, raising=False)
    rc = f.main(["--dry-run", "--tables", "users,ref_countries", "--out", "build/out"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "WOULD FETCH users" in out
    assert "WOULD FETCH ref_countries" in out
    assert "build/out/users.sql" in out


def test_requires_one_mode(monkeypatch):
    import pytest
    with pytest.raises(SystemExit):
        f.main([])


def test_real_run_writes_files_and_returns_exit_codes(monkeypatch, tmp_path, capsys):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)

    import fetch_ref_data as f

    # Fake driver, token, connection
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: "ODBC Driver 18 for SQL Server")
    monkeypatch.setattr(f, "get_access_token", lambda cfg: "FAKE_TOKEN")
    cur = FakeCursor(["id", "name"], [(1, "a"), (2, "b")])
    conn = FakeConn(cur)
    monkeypatch.setattr(f, "build_connection", lambda server, db, token, driver: conn)

    out = tmp_path / "out"
    rc = f.main(["--tables", "users", "--out", str(out), "--schema", "dbo"])

    assert rc == 0
    written = (out / "users.sql").read_text()
    assert "INSERT INTO users (id, name) VALUES" in written
    assert "Rows: 2" in written


def test_real_run_reports_missing_env_and_exits_2(monkeypatch, tmp_path, capsys):
    for k in ["AZURE_SQL_SERVER", "AZURE_SQL_DATABASE", "AZURE_SQL_USERNAME",
              "AZURE_SQL_PASSWORD", "AZURE_TENANT_ID"]:
        monkeypatch.delenv(k, raising=False)
    import fetch_ref_data as f
    rc = f.main(["--tables", "users", "--out", str(tmp_path)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "AZURE_SQL_SERVER" in err


def test_real_run_exits_4_when_driver_missing(monkeypatch, tmp_path):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import fetch_ref_data as f
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: None)
    rc = f.main(["--tables", "users", "--out", str(tmp_path)])
    assert rc == 4


def test_real_run_exits_6_on_truncation(monkeypatch, tmp_path):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import fetch_ref_data as f
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: "ODBC Driver 18 for SQL Server")
    monkeypatch.setattr(f, "get_access_token", lambda cfg: "T")
    cur = FakeCursor(["id"], [(i,) for i in range(20)])
    conn = FakeConn(cur)
    monkeypatch.setattr(f, "build_connection", lambda *a, **kw: conn)
    rc = f.main(["--tables", "t", "--out", str(tmp_path), "--max-rows", "5"])
    assert rc == 6


def test_real_run_exits_5_on_missing_table_but_writes_others(monkeypatch, tmp_path):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import fetch_ref_data as f

    conns = iter([
        FakeConnThatFails(),       # for "missing"
        FakeConnSimple([(1, "a")]),  # for "good"
    ])
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: "ODBC Driver 18 for SQL Server")
    monkeypatch.setattr(f, "get_access_token", lambda cfg: "T")
    monkeypatch.setattr(f, "build_connection", lambda *a, **kw: next(conns))

    rc = f.main(["--tables", "missing,good", "--out", str(tmp_path)])
    assert rc == 5
    assert (tmp_path / "good.sql").exists()
    assert not (tmp_path / "missing.sql").exists()


def test_real_run_exits_3_on_token_failure(monkeypatch, tmp_path, capsys):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import fetch_ref_data as f
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: "ODBC Driver 18 for SQL Server")

    def _boom(_cfg):
        raise RuntimeError("AD password expired")
    monkeypatch.setattr(f, "get_access_token", _boom)

    rc = f.main(["--tables", "users", "--out", str(tmp_path)])
    assert rc == 3
    err = capsys.readouterr().err
    assert "failed to obtain Azure access token" in err
    assert "AD password expired" in err


def test_real_run_exits_3_on_connection_failure(monkeypatch, tmp_path, capsys):
    env = {
        "AZURE_SQL_SERVER": "srv", "AZURE_SQL_DATABASE": "db",
        "AZURE_SQL_USERNAME": "u", "AZURE_SQL_PASSWORD": "p",
        "AZURE_TENANT_ID": "tid",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import fetch_ref_data as f
    monkeypatch.setattr(f, "detect_odbc_driver", lambda: "ODBC Driver 18 for SQL Server")
    monkeypatch.setattr(f, "get_access_token", lambda cfg: "TOKEN")

    def _boom(*a, **kw):
        raise RuntimeError("network unreachable")
    monkeypatch.setattr(f, "build_connection", _boom)

    rc = f.main(["--tables", "users", "--out", str(tmp_path)])
    assert rc == 3
    err = capsys.readouterr().err
    assert "failed to connect to Azure SQL" in err
    assert "network unreachable" in err


def test_script_runs_as_main_process(tmp_path):
    import subprocess
    import sys
    script_dir = os.path.join(
        os.path.dirname(__file__), "..",
        ".opencode", "skills", "fetching-test-reference-data", "scripts",
    )
    script = os.path.join(script_dir, "fetch_ref_data.py")
    fix = os.path.join(os.path.dirname(__file__), "fixtures", "whitelist_sample.txt")
    result = subprocess.run(
        [sys.executable, script, "--list", "--whitelist", fix],
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "users" in result.stdout
    assert "ref_countries" in result.stdout


def test_tables_warns_on_non_whitelisted_name(monkeypatch, tmp_path, capsys):
    import fetch_ref_data as f
    wl = tmp_path / "wl.txt"
    wl.write_text("users\n")
    monkeypatch.delenv("AZURE_SQL_SERVER", raising=False)
    # dry-run so no DB needed
    rc = f.main(["--dry-run", "--tables", "users,unknown_tbl",
                 "--whitelist", str(wl), "--out", str(tmp_path)])
    err = capsys.readouterr().err
    assert "unknown_tbl" in err
    assert "not in whitelist" in err
    assert rc == 0
