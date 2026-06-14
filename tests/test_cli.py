import os
import fetch_ref_data as f

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "whitelist_sample.txt")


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
