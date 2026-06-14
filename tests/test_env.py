import pytest
import fetch_ref_data as f

FULL = {
    "AZURE_SQL_SERVER": "db.database.chinacloudapi.cn",
    "AZURE_SQL_DATABASE": "mydb",
    "AZURE_SQL_USERNAME": "svc@tenant.partner.onmsuser.cn",
    "AZURE_SQL_PASSWORD": "secret",
    "AZURE_TENANT_ID": "tid",
}


def test_returns_config_when_all_present():
    cfg = f.validate_env(dict(FULL))
    assert cfg["server"] == "db.database.chinacloudapi.cn"
    assert cfg["database"] == "mydb"
    assert cfg["username"] == "svc@tenant.partner.onmsuser.cn"
    assert cfg["password"] == "secret"
    assert cfg["tenant"] == "tid"
    assert cfg["schema"] == "dbo"  # default


def test_uses_explicit_schema():
    env = dict(FULL, AZURE_SQL_SCHEMA="lookup")
    assert f.validate_env(env)["schema"] == "lookup"


@pytest.mark.parametrize("missing", list(FULL.keys()))
def test_missing_var_raises(monkeypatch, missing):
    env = {k: v for k, v in FULL.items() if k != missing}
    with pytest.raises(f.MissingEnvError) as ei:
        f.validate_env(env)
    assert ei.value.missing == [missing]


def test_blank_value_counts_as_missing():
    env = dict(FULL, AZURE_SQL_PASSWORD="")
    with pytest.raises(f.MissingEnvError) as ei:
        f.validate_env(env)
    assert "AZURE_SQL_PASSWORD" in ei.value.missing
