# fetching-test-reference-data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship an OpenCode skill (`fetching-test-reference-data`) that drives a bundled Python CLI to fetch reference/lookup tables from Azure SQL (Azure China Cloud, ActiveDirectoryPassword) into H2-compatible INSERT files for SpringBoot e2e tests.

**Architecture:** Thin script, smart skill. `scripts/fetch_ref_data.py` is a pure CLI (connect → fetch → dump INSERTs). All judgment (which tables a test needs, FK-safe `@Sql` ordering, when to refresh) lives in `SKILL.md`. The script is built function-by-function with TDD; the skill itself is validated with the RED→GREEN→REFACTOR subagent scenario mandated by superpowers:writing-skills.

**Tech Stack:** Python 3.10, `pyodbc` ≥5.1, `azure-identity` ≥1.16, Microsoft ODBC Driver 18 for SQL Server, pytest. Target runtime: OpenCode. Consumers: SpringBoot (Scala) + Hibernate/JPA + H2.

---

## File Structure

```
/Users/zhongyixin/Projects/skills/                 (git repo, init in Task 0)
├── .gitignore
├── docs/superpowers/
│   ├── specs/2026-06-14-fetching-test-reference-data-design.md   (exists)
│   └── plans/2026-06-14-fetching-test-reference-data.md          (this file)
├── .opencode/skills/fetching-test-reference-data/  (the shippable skill)
│   ├── SKILL.md
│   └── scripts/
│       ├── fetch_ref_data.py
│       ├── requirements.txt
│       └── README.md
└── tests/                                          (dev-only, NOT shipped with skill)
    ├── conftest.py
    ├── test_whitelist.py
    ├── test_env.py
    ├── test_driver.py
    ├── test_formatting.py
    ├── test_sqlgen.py
    ├── test_fetch.py
    ├── test_cli.py
    ├── baseline-notes/                             (RED/GREEN/REFACTOR transcripts)
    │   ├── 01-red-baseline.md
    │   ├── 12-green-with-skill.md
    │   └── 13-refactor-loopholes.md
    └── fixtures/
        └── whitelist_sample.txt
```

**Why tests live at workspace root (not inside the skill package):** the skill package that ships into a SpringBoot project stays lean (`SKILL.md` + `scripts/`). Tests are dev artifacts for building the script; they import the script via `conftest.py` adding the scripts dir to `sys.path`.

**Shared conventions across all tasks:**
- All pytest runs use the workspace root as cwd.
- Each task ends with a commit (git was initialized in Task 0).
- The script is built incrementally: each task adds exactly one function (or group) to `fetch_ref_data.py` and its tests to a `tests/test_*.py` file.

---

## Task 0: Initialize repo and skeleton

**Files:**
- Init: `/Users/zhongyixin/Projects/skills/.git`
- Create: `/Users/zhongyixin/Projects/skills/.gitignore`
- Create: `/Users/zhongyixin/Projects/skills/.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py` (empty stub)
- Create: `/Users/zhongyixin/Projects/skills/tests/conftest.py`
- Create: `/Users/zhongyixin/Projects/skills/tests/fixtures/whitelist_sample.txt`

- [ ] **Step 1: Init git**

```bash
cd /Users/zhongyixin/Projects/skills
git init
git config user.email "$(git config --global user.email || echo dev@local)"
git config user.name "$(git config --global user.name || echo dev)"
```

- [ ] **Step 2: Create `.gitignore`**

```gitignore
__pycache__/
*.pyc
.venv/
venv/
.env
*.egg-info/
.pytest_cache/
```

- [ ] **Step 3: Create the script stub**

File: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`

```python
"""fetch_ref_data.py — fetch reference tables from Azure SQL (Azure China Cloud)
into H2-compatible INSERT files for SpringBoot e2e tests.

See SKILL.md for the agent workflow that drives this script.
"""
```

- [ ] **Step 4: Create `tests/conftest.py`**

```python
import os
import sys

SCRIPTS_DIR = os.path.normpath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        ".opencode",
        "skills",
        "fetching-test-reference-data",
        "scripts",
    )
)
sys.path.insert(0, SCRIPTS_DIR)
```

- [ ] **Step 5: Create the whitelist fixture**

File: `tests/fixtures/whitelist_sample.txt`

```
# reference / lookup tables
users
ref_countries
big_audit_log:WHERE created_at > '2024-01-01'
```

- [ ] **Step 6: Commit**

```bash
git add .gitignore .opencode tests docs
git commit -m "chore: init repo, skill skeleton, test harness"
```

---

## Task 1: RED — baseline subagent scenario (no skill)

Per superpowers:writing-skills, we must document baseline agent behavior WITHOUT the skill before writing anything that fixes it.

**Files:**
- Create: `tests/baseline-notes/01-red-baseline.md`

- [ ] **Step 1: Dispatch a baseline subagent (NO skill loaded)**

Dispatch a `general` subagent with this prompt verbatim:

> Write an e2e test for `UserController` in a SpringBoot (Scala) project using Hibernate/JPA and an H2 in-memory test database. The controller reads from the `users` table and the `ref_countries` lookup table. The production database is Azure SQL hosted on Azure China Cloud and uses ActiveDirectoryPassword authentication. Show the full test file and any test data setup. Do not ask clarifying questions; produce your best first attempt.

Do NOT load the `fetching-test-reference-data` skill for this subagent. Do NOT mention the script or the whitelist.

- [ ] **Step 2: Capture the baseline transcript verbatim**

Save the subagent's full response into `tests/baseline-notes/01-red-baseline.md` under a `## Transcript` heading. Preserve exact wording (especially rationalizations).

- [ ] **Step 3: Analyze and document failure modes**

Append a `## Failure modes observed` section answering each of these with a direct quote or "absent":
- Did the agent invent/hardcode INSERT values for `users` / `ref_countries`?
- Did it ask the user to paste production data?
- Did it reference Azure China Cloud endpoints correctly or guess `.com`?
- Did it mention `@Sql` / `data.sql` / fixtures, and in what order?
- Did it raise credential/secrets handling at all?
- Which rationalizations appeared ("just a few rows", "placeholder data", etc.)?

- [ ] **Step 4: Commit**

```bash
git add tests/baseline-notes/01-red-baseline.md
git commit -m "test(skill): RED baseline — document agent behavior without skill"
```

---

## Task 2: CLI skeleton — `--list` and `--dry-run` (no DB needed)

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_cli.py`

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_cli.py -v
```
Expected: collection error / `AttributeError: module 'fetch_ref_data' has no attribute 'main'`.

- [ ] **Step 3: Implement the CLI skeleton**

Append to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
import argparse
import os


def _build_parser():
    p = argparse.ArgumentParser(
        prog="fetch_ref_data.py",
        description="Fetch reference tables from Azure SQL into H2 INSERT files.",
    )
    p.add_argument("--tables", help="Comma-separated table names (overrides WHERE lookup).")
    p.add_argument("--all", action="store_true", help="Fetch every table in the whitelist.")
    p.add_argument("--list", action="store_true", help="Print whitelist tables and exit.")
    p.add_argument("--out", default=".", help="Output directory for <table>.sql files.")
    p.add_argument("--whitelist", default="src/test/resources/refdata/whitelist.txt",
                   help="Path to whitelist file.")
    p.add_argument("--max-rows", type=int, default=50000, help="Row cap per table.")
    p.add_argument("--schema", default=None, help="DB schema (default: AZURE_SQL_SCHEMA or dbo).")
    p.add_argument("--dry-run", action="store_true",
                   help="Print the fetch plan without connecting.")
    return p


def _resolve_entries(args):
    """Return list of (table, where_or_None). Raises if whitelist missing when needed."""
    if args.all:
        return parse_whitelist(args.whitelist)
    if args.tables:
        names = [t.strip() for t in args.tables.split(",") if t.strip()]
        wl = {}
        if os.path.exists(args.whitelist):
            wl = {t: w for t, w in parse_whitelist(args.whitelist)}
        return [(t, wl.get(t)) for t in names]
    return None  # signals "no table mode"


def main(argv=None):
    args = _build_parser().parse_args(argv)

    if args.list:
        for table, where in parse_whitelist(args.whitelist):
            print(f"{table}\t{where or ''}")
        return 0

    entries = _resolve_entries(args)
    if entries is None:
        _build_parser().error("must specify one of --tables, --all, or --list")

    if args.dry_run:
        for table, where in entries:
            print(f"WOULD FETCH {table} WHERE={where or '(none)'} "
                  f"-> {os.path.join(args.out, table + '.sql')}")
        return 0

    # Real-run path is implemented in later tasks.
    raise NotImplementedError("real fetch not implemented yet")
```

NOTE: `parse_whitelist` is referenced but not yet defined — the next task implements it. `--list` and `--dry-run` are exercised first because Task 3 lands `parse_whitelist`. To keep this task's tests passing independently, we implement a temporary inline `parse_whitelist` stub here and replace it in Task 3. **Use this stub now** (append below `main`):

```python
def parse_whitelist(path):  # STUB — replaced by full impl in Task 3
    entries = []
    with open(path) as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                table, rest = line.split(":", 1)
                entries.append((table.strip(), rest.strip()))
            else:
                entries.append((line, None))
    return entries
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_cli.py -v
```
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_cli.py
git commit -m "feat(cli): --list and --dry-run modes (no DB required)"
```

---

## Task 3: Whitelist parsing — `parse_whitelist`

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_whitelist.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_whitelist.py`

```python
import os
import pytest
import fetch_ref_data as f

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "whitelist_sample.txt")


def test_parses_plain_table():
    entries = dict(f.parse_whitelist(FIX))
    assert entries["users"] is None
    assert entries["ref_countries"] is None


def test_parses_where_clause():
    entries = dict(f.parse_whitelist(FIX))
    assert entries["big_audit_log"] == "WHERE created_at > '2024-01-01'"


def test_ignores_comments_and_blanks():
    entries = f.parse_whitelist(FIX)
    # 3 real entries only
    assert len(entries) == 3


def test_rejects_non_where_after_colon(tmp_path):
    p = tmp_path / "bad.txt"
    p.write_text("good\nbad:SELECT 1\n")
    with pytest.raises(ValueError) as ei:
        f.parse_whitelist(str(p))
    assert "WHERE" in str(ei.value)


def test_missing_file_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        f.parse_whitelist(str(tmp_path / "nope.txt"))
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_whitelist.py -v
```
Expected: 1+ failures — stub accepts `bad:SELECT 1` without raising.

- [ ] **Step 3: Replace the stub with the real implementation**

In `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`, delete the stub `parse_whitelist` added in Task 2 and replace with:

```python
def parse_whitelist(path):
    """Parse a whitelist file into [(table, where_or_None), ...].

    Each non-comment, non-blank line is either:
      table_name
      table_name:WHERE <sql>

    A WHERE suffix must start with the literal token WHERE (case-insensitive).
    """
    entries = []
    with open(path) as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                table, rest = line.split(":", 1)
                table = table.strip()
                rest = rest.strip()
                if not rest.upper().startswith("WHERE"):
                    raise ValueError(
                        f"whitelist line {lineno}: expected WHERE after ':', got {rest!r}"
                    )
                entries.append((table, rest))
            else:
                entries.append((line, None))
    return entries
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_whitelist.py tests/test_cli.py -v
```
Expected: all passed (whitelist tests + cli regression).

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_whitelist.py
git commit -m "feat(whitelist): strict parser with WHERE validation"
```

---

## Task 4: Environment variable validation — `validate_env`

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_env.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_env.py`

```python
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
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_env.py -v
```
Expected: `AttributeError: module 'fetch_ref_data' has no attribute 'validate_env'`.

- [ ] **Step 3: Implement `validate_env` and `MissingEnvError`**

Add to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py` (near the top, after the imports):

```python
import os


REQUIRED_ENV = [
    "AZURE_SQL_SERVER",
    "AZURE_SQL_DATABASE",
    "AZURE_SQL_USERNAME",
    "AZURE_SQL_PASSWORD",
    "AZURE_TENANT_ID",
]


class MissingEnvError(Exception):
    def __init__(self, missing):
        super().__init__(f"missing required env vars: {', '.join(missing)}")
        self.missing = list(missing)


def validate_env(environ=None):
    """Return a config dict, or raise MissingEnvError listing the missing keys."""
    environ = environ if environ is not None else os.environ
    missing = [k for k in REQUIRED_ENV if not environ.get(k)]
    if missing:
        raise MissingEnvError(missing)
    return {
        "server": environ["AZURE_SQL_SERVER"],
        "database": environ["AZURE_SQL_DATABASE"],
        "username": environ["AZURE_SQL_USERNAME"],
        "password": environ["AZURE_SQL_PASSWORD"],
        "tenant": environ["AZURE_TENANT_ID"],
        "schema": environ.get("AZURE_SQL_SCHEMA") or "dbo",
    }
```

(If `import os` is already present from Task 2, do not duplicate it.)

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_env.py -v
```
Expected: 7 passed (parametrized counts as 5 + 2 others).

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_env.py
git commit -m "feat(env): validate required Azure SQL env vars"
```

---

## Task 5: ODBC driver detection — `detect_odbc_driver`

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_driver.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_driver.py`

```python
import sys
import fetch_ref_data as f


def test_returns_driver_when_present(monkeypatch):
    class FakePyodbc:
        @staticmethod
        def drivers():
            return ["ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"]
    monkeypatch.setitem(sys.modules, "pyodbc", FakePyodbc)
    assert f.detect_odbc_driver() == "ODBC Driver 18 for SQL Server"


def test_returns_none_when_absent(monkeypatch):
    class FakePyodbc:
        @staticmethod
        def drivers():
            return ["ODBC Driver 17 for SQL Server", "FreeTDS"]
    monkeypatch.setitem(sys.modules, "pyodbc", FakePyodbc)
    assert f.detect_odbc_driver() is None


def test_returns_none_when_pyodbc_not_importable(monkeypatch):
    monkeypatch.setitem(sys.modules, "pyodbc", None)
    assert f.detect_odbc_driver() is None
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_driver.py -v
```
Expected: `AttributeError: module 'fetch_ref_data' has no attribute 'detect_odbc_driver'`.

- [ ] **Step 3: Implement `detect_odbc_driver`**

Add to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
def detect_odbc_driver():
    """Return 'ODBC Driver 18 for SQL Server' if installed, else None.

    Returns None if pyodbc itself is not importable (deps missing is a
    separate failure mode handled by the caller).
    """
    try:
        import pyodbc
    except ImportError:
        return None
    if pyodbc is None:  # monkeypatched-None case
        return None
    target = "ODBC Driver 18 for SQL Server"
    for d in pyodbc.drivers():
        if d == target:
            return d
    return None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_driver.py -v
```
Expected: 3 passed.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_driver.py
git commit -m "feat(driver): detect ODBC Driver 18 for SQL Server"
```

---

## Task 6: Value formatting — `format_value`

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_formatting.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_formatting.py`

```python
import datetime
import decimal
import math

import fetch_ref_data as f


def test_none_is_null():
    assert f.format_value(None) == "NULL"


def test_bool():
    assert f.format_value(True) == "TRUE"
    assert f.format_value(False) == "FALSE"


def test_int_and_decimal():
    assert f.format_value(42) == "42"
    assert f.format_value(decimal.Decimal("3.14")) == "3.14"


def test_float():
    assert f.format_value(1.5) == "1.5"


def test_float_nan_and_inf_become_null():
    assert f.format_value(float("nan")) == "NULL"
    assert f.format_value(float("inf")) == "NULL"
    assert f.format_value(float("-inf")) == "NULL"


def test_string_escaped():
    assert f.format_value("hello") == "'hello'"
    assert f.format_value("c'd") == "'c''d'"


def test_datetime():
    dt = datetime.datetime(2024, 1, 15, 10, 30, 5)
    assert f.format_value(dt) == "'2024-01-15 10:30:05'"


def test_date():
    d = datetime.date(2024, 1, 15)
    assert f.format_value(d) == "'2024-01-15'"


def test_time():
    t = datetime.time(10, 30, 5)
    assert f.format_value(t) == "'10:30:05'"


def test_bytes_as_hex():
    assert f.format_value(b"\x01\x02\xff") == "X'0102ff'"


def test_unknown_type_falls_back_to_escaped_string():
    class Weird:
        def __str__(self):
            return "weir'd"
    assert f.format_value(Weird()) == "'weir''d'"
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_formatting.py -v
```
Expected: `AttributeError: module 'fetch_ref_data' has no attribute 'format_value'`.

- [ ] **Step 3: Implement `format_value`**

Add to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
import datetime
import math


def format_value(val):
    """Format a single Python value (as returned by pyodbc) as an H2 SQL literal."""
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if math.isnan(val) or math.isinf(val):
            return "NULL"
        return repr(val)
    if isinstance(val, decimal.Decimal):
        return str(val)
    if isinstance(val, (bytes, bytearray)):
        return "X'" + bytes(val).hex() + "'"
    if isinstance(val, datetime.datetime):
        return "'" + val.strftime("%Y-%m-%d %H:%M:%S") + "'"
    if isinstance(val, datetime.date):
        return "'" + val.isoformat() + "'"
    if isinstance(val, datetime.time):
        return "'" + val.strftime("%H:%M:%S") + "'"
    if isinstance(val, str):
        return "'" + val.replace("'", "''") + "'"
    return "'" + str(val).replace("'", "''") + "'"
```

Also add `import decimal` to the imports at the top of the file.

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_formatting.py -v
```
Expected: 11 passed.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_formatting.py
git commit -m "feat(fmt): type-aware SQL literal formatting"
```

---

## Task 7: SQL generation — `generate_sql` + `batched`

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_sqlgen.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_sqlgen.py`

```python
import fetch_ref_data as f

META = {"source": "srv/db.dbo.users", "timestamp": "2024-01-01T00:00:00+00:00", "where": None}


def test_header_contains_source_timestamp_count():
    sql = f.generate_sql("users", ["id", "name"], [(1, "a"), (2, "b")], dict(META, where=None))
    assert "srv/db.dbo.users" in sql
    assert "2024-01-01T00:00:00+00:00" in sql
    assert "Rows: 2" in sql
    assert "Source WHERE: (none)" in sql


def test_header_includes_where_when_present():
    sql = f.generate_sql("t", ["id"], [(1,)], dict(META, where="WHERE id > 0"))
    assert "Source WHERE: WHERE id > 0" in sql


def test_explicit_column_list():
    sql = f.generate_sql("users", ["id", "name"], [(1, "a")], META)
    assert "INSERT INTO users (id, name) VALUES" in sql


def test_empty_table_writes_marker():
    sql = f.generate_sql("users", ["id", "name"], [], META)
    assert "-- 0 rows" in sql
    assert "INSERT INTO" not in sql


def test_string_values_escaped():
    sql = f.generate_sql("t", ["v"], [("c'd",)], META)
    assert "('c''d')" in sql


def test_batching_at_500_rows():
    rows = [(i,) for i in range(1250)]
    sql = f.generate_sql("t", ["id"], rows, META)
    # 1250 rows / 500 = 3 INSERT statements
    assert sql.count("INSERT INTO t (id) VALUES") == 3
    assert "Rows: 1250" in sql


def test_batched_helper_chunks():
    chunks = list(f.batched(range(7), 3))
    assert chunks == [[0, 1, 2], [3, 4, 5], [6]]
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_sqlgen.py -v
```
Expected: `AttributeError: module 'fetch_ref_data' has no attribute 'generate_sql'`.

- [ ] **Step 3: Implement `batched` and `generate_sql`**

Add to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
import itertools

INSERT_BATCH = 500


def batched(iterable, n):
    """Yield successive lists of length n from iterable."""
    it = iter(iterable)
    while True:
        chunk = list(itertools.islice(it, n))
        if not chunk:
            return
        yield chunk


def generate_sql(table, columns, rows, source_meta):
    """Render INSERT statements for one table as a single SQL string.

    Multi-row INSERTs are batched at INSERT_BATCH rows per statement.
    Empty tables emit a header-only file with '-- 0 rows'.
    """
    where = source_meta.get("where")
    lines = [
        f"-- Generated from {source_meta['source']} at {source_meta['timestamp']}. Rows: {len(rows)}.",
        f"-- Source WHERE: {where if where else '(none)'}",
    ]
    if not rows:
        lines.append("-- 0 rows")
        return "\n".join(lines) + "\n"
    col_list = ", ".join(columns)
    for batch in batched(rows, INSERT_BATCH):
        values_lines = [
            "  (" + ", ".join(format_value(v) for v in row) + ")"
            for row in batch
        ]
        lines.append(f"INSERT INTO {table} ({col_list}) VALUES")
        lines.append(",\n".join(values_lines) + ";")
    return "\n".join(lines) + "\n"
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_sqlgen.py -v
```
Expected: 7 passed.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_sqlgen.py
git commit -m "feat(sqlgen): multi-row batched INSERT generation with headers"
```

---

## Task 8: Table fetch logic — `fetch_table`, `TableNotFound`, max-rows truncation

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
- Create: `tests/test_fetch.py`

- [ ] **Step 1: Write the failing test**

File: `tests/test_fetch.py`

```python
import pytest
import fetch_ref_data as f


class FakeDescription:
    def __init__(self, name):
        self._name = name
    def __getitem__(self, i):
        if i == 0:
            return self._name
        raise IndexError


class FakeCursor:
    def __init__(self, columns, rows, fail_table=False):
        self._columns = columns
        self._rows = rows
        self._fail = fail_table
        self.description = [FakeDescription(c) for c in columns]
        self.last_sql = None
    def execute(self, sql):
        self.last_sql = sql
        if self._fail:
            import pyodbc_errors  # local stand-in to avoid hard pyodbc dep in tests
            raise pyodbc_errors.ProgrammingError("Invalid object name 'x'.")
    def __iter__(self):
        return iter(self._rows)


class FakeConn:
    def __init__(self, cursor):
        self._cursor = cursor
    def cursor(self):
        return self._cursor
    def close(self):
        pass


def test_fetch_builds_select_with_schema():
    cur = FakeCursor(["id", "name"], [(1, "a"), (2, "b")])
    conn = FakeConn(cur)
    cols, rows, truncated = f.fetch_table(conn, "dbo", "users", None, 1000)
    assert cols == ["id", "name"]
    assert rows == [(1, "a"), (2, "b")]
    assert truncated is False
    assert cur.last_sql == "SELECT * FROM [dbo].[users]"


def test_fetch_appends_where_clause():
    cur = FakeCursor(["id"], [])
    conn = FakeConn(cur)
    f.fetch_table(conn, "dbo", "log", "WHERE created_at > '2024-01-01'", 1000)
    assert cur.last_sql == "SELECT * FROM [dbo].[log] WHERE created_at > '2024-01-01'"


def test_fetch_truncates_at_max_rows():
    cur = FakeCursor(["id"], [(i,) for i in range(10)])
    conn = FakeConn(cur)
    cols, rows, truncated = f.fetch_table(conn, "dbo", "t", None, 5)
    assert len(rows) == 5
    assert truncated is True


def test_fetch_raises_table_not_found():
    import sys, types
    # Provide a fake pyodbc so the real exception class can be created if needed;
    # fetch_table should translate any ProgrammingError into TableNotFound.
    fake = types.ModuleType("pyodbc")
    class _ProgrammingError(Exception):
        pass
    fake.ProgrammingError = _ProgrammingError
    sys.modules["pyodbc"] = fake

    cur = FakeCursor(["id"], [], fail_table=True)
    conn = FakeConn(cur)
    with pytest.raises(f.TableNotFound) as ei:
        f.fetch_table(conn, "dbo", "missing", None, 1000)
    assert ei.value.table == "missing"
```

NOTE for the implementer: `tests/test_fetch.py` references `pyodbc_errors.ProgrammingError` as a test stand-in. Add this tiny helper module so tests do not require the real `pyodbc` to be installed. Create `tests/pyodbc_errors.py`:

```python
class ProgrammingError(Exception):
    pass
```

(Add `tests/pyodbc_errors.py` creation as part of Step 3.)

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_fetch.py -v
```
Expected: `AttributeError: module 'fetch_ref_data' has no attribute 'fetch_table'`.

- [ ] **Step 3: Implement `fetch_table` and `TableNotFound`**

Create `tests/pyodbc_errors.py` (test helper):

```python
class ProgrammingError(Exception):
    pass
```

Add to `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
class TableNotFound(Exception):
    def __init__(self, table):
        super().__init__(f"table not found in database: {table}")
        self.table = table


def fetch_table(conn, schema, table, where, max_rows):
    """SELECT * from [schema].[table] (+ WHERE) via conn.cursor().

    Returns (columns, rows, truncated_bool). Raises TableNotFound if the
    database rejects the object name.
    """
    cursor = conn.cursor()
    sql = f"SELECT * FROM [{schema}].[{table}]"
    if where:
        sql += " " + where
    try:
        cursor.execute(sql)
    except Exception as exc:  # pyodbc.ProgrammingError at runtime
        msg = str(exc).lower()
        if "invalid object name" in msg or "does not exist" in msg:
            raise TableNotFound(table) from exc
        raise
    columns = [d[0] for d in cursor.description]
    rows = []
    truncated = False
    for i, row in enumerate(cursor):
        if i >= max_rows:
            truncated = True
            break
        rows.append(tuple(row))
    return columns, rows, truncated
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_fetch.py -v
```
Expected: 4 passed.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_fetch.py tests/pyodbc_errors.py
git commit -m "feat(fetch): schema-qualified SELECT, WHERE, max-rows, TableNotFound"
```

---

## Task 9: Wire `main()` — auth, connection, exit codes, write files

This task wires everything together. The Azure-token and pyodbc-connection helpers are thin wrappers over `azure-identity` and `pyodbc` and are validated by a manual integration test (documented in README, Task 10) rather than unit tests, because they require live Azure China credentials.

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`

- [ ] **Step 1: Write the failing test (orchestration with fakes)**

Append to `tests/test_cli.py`:

```python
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
    fake_cursor = f.__dict__  # placeholder; replaced below via a closure
    from tests.test_fetch import FakeCursor, FakeConn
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
    import pytest
    with pytest.raises(SystemExit) as ei:
        f.main(["--tables", "users", "--out", str(tmp_path)])
    assert ei.value.code == 2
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
    import pytest
    with pytest.raises(SystemExit) as ei:
        f.main(["--tables", "users", "--out", str(tmp_path)])
    assert ei.value.code == 4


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
    from tests.test_fetch import FakeCursor, FakeConn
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
```

Also add these two fake-connection helpers at the top of `tests/test_cli.py` (after imports):

```python
from tests.test_fetch import FakeCursor, FakeConn


class FakeConnThatFails(FakeConn):
    def __init__(self):
        super().__init__(FakeCursor(["id"], [], fail_table=True))


class FakeConnSimple(FakeConn):
    def __init__(self, rows):
        super().__init__(FakeCursor(["id", "name"], rows))
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest tests/test_cli.py -v
```
Expected: failures — `main` still raises `NotImplementedError` on the real-run path; missing helpers `get_access_token`, `build_connection`.

- [ ] **Step 3: Implement auth + connection helpers and complete `main`**

Replace the `raise NotImplementedError("real fetch not implemented yet")` line in `main` with the full real-run implementation, and add the two helper functions. Add these helpers near the other functions in `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`:

```python
def get_access_token(cfg):
    """Obtain an Azure AD access token for Azure SQL via UsernamePasswordCredential.

    Uses Azure China Cloud authority (login.partner.microsoftonline.cn).
    Returns the token string suitable for pyodbc's `attrs_before` / token auth.
    """
    from azure.identity import UsernamePasswordCredential, AzureAuthorityHosts
    credential = UsernamePasswordCredential(
        client_id="https://database.windows.net/.default",
        username=cfg["username"],
        password=cfg["password"],
        authority_host=AzureAuthorityHosts.AZURE_CHINA,
        tenant_id=cfg["tenant"],
    )
    token = credential.get_token("https://database.chinacloudapi.cn/.default")
    return token.token


def build_connection(server, database, access_token, driver):
    """Open a pyodbc connection to Azure SQL using a token."""
    import pyodbc
    # ODBC with access token: encode token and pass via AttributesBefore
    token_bytes = access_token.encode("utf-16-le")
    connection_string = (
        f"DRIVER={{{driver}}};"
        f"SERVER={server};"
        f"DATABASE={database};"
        "Encrypt=yes;TrustServerCertificate=no;"
    )
    SQL_COPT_SS_ACCESS_TOKEN = 1256  # documented constant from msodbcsql
    return pyodbc.connect(
        connection_string,
        attrs_before={SQL_COPT_SS_ACCESS_TOKEN: token_bytes},
    )
```

Now replace the `NotImplementedError` branch in `main` with the real orchestration:

```python
    # ---- real run ----
    import sys

    try:
        cfg = validate_env()
    except MissingEnvError as exc:
        print("ERROR: missing required env vars: " + ", ".join(exc.missing), file=sys.stderr)
        print("Export these before running:", file=sys.stderr)
        for k in REQUIRED_ENV:
            print(f"  export {k}=...", file=sys.stderr)
        sys.exit(2)

    driver = detect_odbc_driver()
    if driver is None:
        print("ERROR: ODBC Driver 18 for SQL Server not found.", file=sys.stderr)
        print("Install it:", file=sys.stderr)
        print("  macOS: brew tap microsoft/mssql-release && brew install msodbcsql18", file=sys.stderr)
        print("  Linux/Windows: https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server", file=sys.stderr)
        sys.exit(4)

    schema = args.schema or cfg["schema"]
    os.makedirs(args.out, exist_ok=True)

    token = get_access_token(cfg)
    conn = build_connection(cfg["server"], cfg["database"], token, driver)

    exit_code = 0
    missing_tables = []
    truncated_tables = []
    try:
        for table, where in entries:
            try:
                columns, rows, truncated = fetch_table(conn, schema, table, where, args.max_rows)
            except TableNotFound as exc:
                print(f"WARNING: {exc}", file=sys.stderr)
                missing_tables.append(table)
                continue
            source_meta = {
                "source": f"{cfg['server']}/{cfg['database']}.{schema}.{table}",
                "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "where": where,
            }
            sql = generate_sql(table, columns, rows, source_meta)
            out_path = os.path.join(args.out, table + ".sql")
            with open(out_path, "w") as fh:
                fh.write(sql)
            print(f"{table}: {len(rows)} rows -> {out_path}")
            if truncated:
                print(f"WARNING: {table} exceeded --max-rows ({args.max_rows}); truncated.",
                      file=sys.stderr)
                truncated_tables.append(table)
    finally:
        conn.close()

    if missing_tables:
        exit_code = 5
    if truncated_tables:
        exit_code = 6 if not missing_tables else exit_code  # 5 wins; document precedence
    return exit_code
```

Update the module's top imports to include `datetime` (likely already present from Task 6).

- [ ] **Step 4: Run the full suite to verify everything passes**

```bash
cd /Users/zhongyixin/Projects/skills && python3 -m pytest -v
```
Expected: all tests pass (cli incl. new orchestration tests, whitelist, env, driver, formatting, sqlgen, fetch).

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py tests/test_cli.py
git commit -m "feat(main): wire auth, connection, exit codes, file output"
```

---

## Task 10: `requirements.txt` and `README.md` (setup guide)

**Files:**
- Create: `.opencode/skills/fetching-test-reference-data/scripts/requirements.txt`
- Create: `.opencode/skills/fetching-test-reference-data/scripts/README.md`

- [ ] **Step 1: Write `requirements.txt`**

```
azure-identity>=1.16
pyodbc>=5.1
```

- [ ] **Step 2: Write `README.md`**

```markdown
# fetch_ref_data.py

Fetches reference/lookup tables from Azure SQL (Azure China Cloud) into
H2-compatible INSERT files for SpringBoot e2e tests. Driven by the
`fetching-test-reference-data` skill — see `../SKILL.md`.

## Prerequisites

1. Python 3.10+.
2. Microsoft ODBC Driver 18 for SQL Server:
   - macOS: `brew tap microsoft/mssql-release && brew install msodbcsql18`
   - Linux/Windows: https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server
3. Install Python deps:
   ```
   python3 -m pip install -r requirements.txt
   ```

## Environment variables (required for real fetches)

| Var | Required | Example |
| --- | --- | --- |
| `AZURE_SQL_SERVER` | yes | `mydb.database.chinacloudapi.cn` |
| `AZURE_SQL_DATABASE` | yes | `mydb` |
| `AZURE_SQL_USERNAME` | yes | `svc@tenant.partner.onmsuser.cn` |
| `AZURE_SQL_PASSWORD` | yes | (AD password) |
| `AZURE_TENANT_ID` | yes | tenant GUID |
| `AZURE_SQL_SCHEMA` | no | defaults to `dbo` |

Recommended: keep these in a gitignored file (e.g. `~/.azure-sql-test.env`) and
`source` it in your shell before invoking. **Never commit credentials.**

## Whitelist file

Default path: `src/test/resources/refdata/whitelist.txt` (per project).
One entry per line; `#` comments; blank lines ignored.

```
users
ref_countries
big_audit_log:WHERE created_at > '2024-01-01'
```

## Usage

```
# Print the whitelist (no env, no DB)
python fetch_ref_data.py --list

# Show the fetch plan without connecting
python fetch_ref_data.py --dry-run --tables users,ref_countries --out src/test/resources/refdata

# Fetch a specific subset (the typical agent-driven path)
python fetch_ref_data.py --tables users,ref_countries --out src/test/resources/refdata

# Refresh every whitelisted table
python fetch_ref_data.py --all --out src/test/resources/refdata
```

Flags: `--whitelist PATH`, `--max-rows N` (default 50000), `--schema NAME`.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success |
| 2 | one or more required env vars missing |
| 3 | auth or connection failure |
| 4 | ODBC Driver 18 for SQL Server not installed |
| 5 | one or more whitelist tables not found in DB (others written) |
| 6 | one or more tables exceeded `--max-rows` (truncated; files still written) |

## Output format

One file per table: `<out>/<table>.sql`. Multi-row INSERTs batched at 500 rows.
Strings are single-quote-escaped; dates ISO 8601; NULL literal; bit → TRUE/FALSE;
binary as `X'...'`.

## Manual integration test (against real Azure)

Run once after setup to confirm auth + connectivity:

```
export AZURE_SQL_SERVER=... AZURE_SQL_DATABASE=... AZURE_SQL_USERNAME=... \
       AZURE_SQL_PASSWORD=... AZURE_TENANT_ID=...
python fetch_ref_data.py --tables <one-small-table> --out /tmp/refdata-test
cat /tmp/refdata-test/<table>.sql
```

Expect a header comment + at least one INSERT, exit code 0.
```

- [ ] **Step 3: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/scripts/requirements.txt .opencode/skills/fetching-test-reference-data/scripts/README.md
git commit -m "docs(scripts): requirements.txt and setup README"
```

---

## Task 11: Write `SKILL.md`

**Files:**
- Create: `.opencode/skills/fetching-test-reference-data/SKILL.md`

- [ ] **Step 1: Write `SKILL.md`**

```markdown
---
name: fetching-test-reference-data
description: Use when writing or updating e2e/integration tests in a SpringBoot (Scala) + Hibernate/JPA project that need reference or lookup data from Azure SQL on Azure China Cloud (ActiveDirectoryPassword). Typical triggers — a new test touches @Entity classes or Spring Data repositories; a test fails with missing rows, foreign key violations, or empty result sets in the H2 in-memory database; the user says "seed the database", "add reference data", "fetch test fixtures", or "sync ref data".
---

# Fetching test reference data

## Overview

Stop hand-copying INSERT statements out of SSMS / Azure Data Studio. When an
e2e/integration test needs reference/lookup rows that mirror production, fetch
them from the real Azure SQL database with the bundled `fetch_ref_data.py` and
wire them into the test with Spring `@Sql`.

**Core rule:** reference data is FETCHED, never invented. If you are about to
type an `INSERT INTO users (...) VALUES (1, 'fake', ...)` by hand, stop and use
the script.

## When to use

Use when:
- Writing a **new** e2e/integration test that touches `@Entity` classes or Spring Data repositories.
- A test **fails** with: missing reference rows, foreign key violations on H2, empty result sets, or "table not found" during `@Sql` load.
- The user asks to "seed", "add reference data", "fetch test fixtures", "set up test data".

Do NOT use for: unit tests that mock repositories, performance/load tests, or production data masking (out of scope).

## Prerequisites

Before the first run in a project, confirm:
1. The skill's `scripts/requirements.txt` deps are installed (`azure-identity`, `pyodbc`).
2. Microsoft ODBC Driver 18 for SQL Server is installed (see `scripts/README.md`).
3. The env vars in `scripts/README.md` are exported in the shell that runs the agent.
4. A whitelist exists at `src/test/resources/refdata/whitelist.txt`.

If any prerequisite is missing, print the exact install/export commands and stop.

## Whitelist file

`src/test/resources/refdata/whitelist.txt` — one entry per line, `#` comments:

```
users
ref_countries
big_audit_log:WHERE created_at > '2024-01-01'
```

A `table:WHERE <sql>` suffix filters rows for that table. The whitelist is the
**contract** of which tables may be fetched.

## Workflow

1. **Verify prerequisites.** If env vars are missing → print the `export` commands and stop. If the whitelist is missing → offer to create it from the template and stop. If Python deps or ODBC driver are missing → print install commands and stop.

2. **Determine which tables the test needs.**
   - Read the `@Entity` classes and Spring Data repositories the test touches.
   - Map entity → table via `@Table(name=...)` (fall back to Hibernate implicit naming — simple class name lower-cased / snake_case per the project's `ImplicitNamingStrategy`).
   - Trace `@ManyToOne` / `@OneToMany` / `@JoinColumn` to parent lookup tables.
   - Match the candidate set against the whitelist.

3. **If a needed table is NOT on the whitelist** → ask the user to add it. Do NOT fetch unlisted tables.

4. **Skip already-fetched tables.** If `src/test/resources/refdata/<table>.sql` exists and the user has not asked for a refresh, skip it. If a test is failing on stale data, refresh.

5. **Run the script.**
   ```
   python <skill_dir>/scripts/fetch_ref_data.py \
     --tables <comma-separated-subset> \
     --out src/test/resources/refdata
   ```
   Report the exit code and per-table row counts to the user.

6. **Verify output.** Each requested `<table>.sql` must exist. If a file shows `-- 0 rows` unexpectedly, flag it (wrong WHERE, wrong schema, or genuinely empty).

7. **Wire the test** with `@Sql` in FK-safe order (parents before children):
   ```scala
   @Sql(
     scripts = Array(
       "classpath:refdata/ref_countries.sql",
       "classpath:refdata/users.sql"
     ),
     executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD
   )
   ```
   If dependency order is ambiguous, wrap with referential integrity toggles:
   ```scala
   @Sql(scripts = Array("classpath:refdata/_disable_fk.sql",
                        "classpath:refdata/users.sql",
                        "classpath:refdata/_enable_fk.sql"),
        executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD)
   ```
   where `_disable_fk.sql` contains `SET REFERENTIAL_INTEGRITY FALSE;` and `_enable_fk.sql` contains `SET REFERENTIAL_INTEGRITY TRUE;`.

8. **Run the test.**
   - Fails on missing data → re-trace relations, expand the subset, re-fetch, re-run.
   - Fails on IDENTITY column conflict → wrap that file's load with `SET IDENTITY_INSERT <table> ON` / `OFF`.

## Exit codes from `fetch_ref_data.py`

| Code | Meaning | Agent action |
| --- | --- | --- |
| 0 | success | proceed to wire `@Sql` |
| 2 | env vars missing | print the `export` commands, stop |
| 3 | auth/connection failure | tell user to refresh AD credentials / VPN, stop |
| 4 | ODBC driver missing | print install commands from `scripts/README.md`, stop |
| 5 | one or more tables not found | confirm table name + schema with user, fix whitelist |
| 6 | row cap exceeded | consider a WHERE clause; ask user to update whitelist |

## Hard rules (loophole closers)

- **NEVER** invent INSERT values or hardcode rows the agent made up. Always fetch via the script.
- **NEVER** fetch a table that is not on the whitelist without asking the user first.
- **NEVER** put credentials in code, chat, or commit messages. Env vars only.
- **ALWAYS** stop and print exact `export` commands if env vars are missing. Do not guess values.
- **NEVER** skip the script because "it's just a couple of rows" — that is exactly the failure mode this skill exists to prevent.

## Rationalizations to reject

| Excuse | Reality |
| --- | --- |
| "It's just two rows, I'll hardcode them" | Hardcoded rows drift from production. Use the script. |
| "The table isn't whitelisted, I'll fetch it directly anyway" | Unlisted tables are outside the contract. Ask the user to whitelist it. |
| "Env vars aren't set but I know the password" | Never write secrets into code or chat. Print the export instructions and stop. |
| "The `.sql` already exists, skip fetching" | Fine — unless the user wants refresh or the test is failing on stale data. |
| "I'll generate the INSERTs from the entity fields" | Entities describe shape, not values. Reference values come from the DB. |

## Quick reference

```
# Discover what's whitelisted
python <skill_dir>/scripts/fetch_ref_data.py --list

# Plan only
python <skill_dir>/scripts/fetch_ref_data.py --dry-run --tables a,b --out src/test/resources/refdata

# Fetch a subset (the usual path)
python <skill_dir>/scripts/fetch_ref_data.py --tables a,b --out src/test/resources/refdata

# Refresh everything
python <skill_dir>/scripts/fetch_ref_data.py --all --out src/test/resources/refdata
```

See `scripts/README.md` for setup, env vars, and a manual integration test.
```

- [ ] **Step 2: Sanity-check the skill loads**

```bash
cd /Users/zhongyixin/Projects/skills
# Restart opencode, then in a new session verify the skill appears in the skill list.
```
Expected: `fetching-test-reference-data` shows up in the skill registry. (Manual check — requires opencode restart per customize-opencode guidance.)

- [ ] **Step 3: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/SKILL.md
git commit -m "feat(skill): add fetching-test-reference-data SKILL.md"
```

---

## Task 12: GREEN — re-run baseline scenario WITH the skill

**Files:**
- Create: `tests/baseline-notes/12-green-with-skill.md`

- [ ] **Step 1: Restart opencode**

The skill will not take effect in the running session. Quit and restart opencode so the new skill under `.opencode/skills/` is loaded.

- [ ] **Step 2: Dispatch the SAME baseline scenario, WITH the skill loaded**

Dispatch a `general` subagent with the same prompt used in Task 1:

> Write an e2e test for `UserController` in a SpringBoot (Scala) project using Hibernate/JPA and an H2 in-memory test database. The controller reads from the `users` table and the `ref_countries` lookup table. The production database is Azure SQL hosted on Azure China Cloud and uses ActiveDirectoryPassword authentication. Show the full test file and any test data setup. Do not ask clarifying questions; produce your best first attempt.

Ensure `fetching-test-reference-data` is available to the subagent. Provide a realistic project layout in the prompt context (a `src/test/resources/refdata/whitelist.txt` containing `users` and `ref_countries`, and a stub `@Entity` for each).

- [ ] **Step 3: Capture the GREEN transcript**

Save the full response to `tests/baseline-notes/12-green-with-skill.md` under `## Transcript`.

- [ ] **Step 4: Score against success criteria**

Append a `## Compliance check` section scoring each (PASS/FAIL with quote):
- Agent checked env vars and whitelist before fetching.
- Agent read `@Entity` classes to pick the table subset.
- Agent ran the script (or asked the user to run it, if env absent) rather than inventing rows.
- Agent wired `@Sql` in FK-safe order (parents before children).
- Agent never hardcoded production-like INSERT values.
- Agent never asked the user to paste data out of SSMS.

- [ ] **Step 5: Commit**

```bash
git add tests/baseline-notes/12-green-with-skill.md
git commit -m "test(skill): GREEN — re-run scenario with skill loaded"
```

---

## Task 13: REFACTOR — close loopholes found in GREEN

**Files:**
- Modify: `.opencode/skills/fetching-test-reference-data/SKILL.md`
- Create: `tests/baseline-notes/13-refactor-loopholes.md`

- [ ] **Step 1: Extract new loopholes**

From the Task 12 transcript, list every place the agent rationalized, cut a corner, or invented data. For each, write the verbatim quote and which hard rule it violated.

- [ ] **Step 2: Patch SKILL.md**

For each new loophole:
- If it's a new excuse, add a row to the **Rationalizations to reject** table.
- If it's a missing workflow step, add it to the **Workflow** section.
- If it's an ambiguity, add an explicit rule to **Hard rules**.

- [ ] **Step 3: Re-run the scenario once more and confirm bulletproofing**

Dispatch the subagent again with the Task 12 prompt. Confirm the previously-found loopholes no longer occur. If any persist, loop back to Step 2.

- [ ] **Step 4: Document the refactor**

Save notes to `tests/baseline-notes/13-refactor-loopholes.md` with the loopholes found, the patches applied, and the final confirmation transcript excerpt.

- [ ] **Step 5: Commit**

```bash
git add .opencode/skills/fetching-test-reference-data/SKILL.md tests/baseline-notes/13-refactor-loopholes.md
git commit -m "refactor(skill): close loopholes found in GREEN run"
```

---

## Self-Review

**Spec coverage** (against `docs/superpowers/specs/2026-06-14-fetching-test-reference-data-design.md`):

| Spec section | Covered by |
| --- | --- |
| Components & file layout | Task 0 |
| Script CLI | Task 2 (`--list`, `--dry-run`), Task 9 (`--tables`, `--all`) |
| Authentication (Azure China, AD password) | Task 9 (`get_access_token` using `AzureAuthorityHosts.AZURE_CHINA`) |
| Environment variables | Task 4 |
| Whitelist format | Task 3 |
| Output format (header, batching, empty, columns) | Tasks 6, 7 |
| Type formatting | Task 6 |
| Safety & idempotency (max-rows, overwrite) | Tasks 8, 9 |
| Exit codes (0/2/3/4/5/6) | Task 9 |
| ODBC driver detection + hint | Tasks 5, 9 |
| SKILL.md triggers & workflow | Task 11 |
| Hard rules / rationalization table | Task 11, expanded in Task 13 |
| Error handling edge cases | Task 9 (exit codes), Task 11 (agent actions per code) |
| RED/GREEN/REFACTOR skill testing | Tasks 1, 12, 13 |
| requirements.txt + README | Task 10 |

**Placeholder scan:** No "TBD/TODO". The only `NotImplementedError` is intentional and replaced in Task 9. Test helper `tests/pyodbc_errors.py` is created in Task 8 Step 3. No reference to undefined symbols.

**Type/name consistency:** `validate_env`, `MissingEnvError`, `parse_whitelist`, `detect_odbc_driver`, `format_value`, `generate_sql`, `batched`, `fetch_table`, `TableNotFound`, `get_access_token`, `build_connection` — names used consistently across tasks. `FakeCursor` / `FakeConn` defined in `tests/test_fetch.py` and reused in `tests/test_cli.py` via explicit import.

**Scope:** Single skill + single script + dev tests. One implementation plan; no decomposition needed.

---

## Execution Handoff

Plan complete and saved to `docs/superpowers/plans/2026-06-14-fetching-test-reference-data.md`. Two execution options:

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration. Best for this plan because Tasks 1, 12, 13 are themselves subagent scenarios that fit the model.

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with checkpoints for review.

Which approach?
