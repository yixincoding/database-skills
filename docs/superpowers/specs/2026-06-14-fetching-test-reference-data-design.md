# Design: fetching-test-reference-data skill

**Date:** 2026-06-14
**Status:** Approved (brainstorming complete)
**Target environment:** OpenCode, SpringBoot (Scala) + Hibernate/JPA, Azure SQL (Azure China Cloud), H2 in-memory for e2e/integration tests.

## Problem

Writing e2e tests against an H2 in-memory database requires reference/lookup data that mirrors production. Today this data is copied manually from Azure SQL (Azure China Cloud, ActiveDirectoryPassword auth) into SQL INSERT files — slow, error-prone, and the biggest manual cost of e2e test authoring.

## Goal

A skill that, when an agent is creating or fixing an e2e/integration test requiring reference data, drives a bundled helper script to fetch the needed tables from the real Azure SQL database and emit H2-compatible INSERT files into the test resources folder.

## Non-goals

- Schema (DDL) generation. Hibernate `ddl-auto` or an existing `schema.sql` owns table creation. The script emits **INSERTs only**.
- Production data masking / PII scrubbing. Out of scope for v1 (see Future Work).
- A Spring `@TestConfiguration`-based alternative. Rejected in brainstorming (Approach C) as too invasive.

## Approach chosen

**Approach A — Thin script, smart skill.** The Python script is a pure CLI (connect, fetch, dump). All judgment (which tables a test needs, FK-safe load order, when to refresh, how to wire `@Sql`) lives in `SKILL.md`. This matches the skill philosophy ("skill = brain, script = tool") and leans on what agents already do well (reading `@Entity` classes).

Rejected alternatives:
- **Approach B (fat script):** script queries `sys.foreign_keys`, emits load-order manifests, validates H2 types. More robust ordering but ~400 lines duplicating logic the agent handles by reading entities.
- **Approach C (Spring `@TestConfiguration`):** skip SQL files, generate Scala config that inserts via JPA. Native to Spring but invasive and fights the existing H2 + `data.sql` workflow.

## Components & file layout

Skill is **project-local** at `.opencode/skills/fetching-test-reference-data/` (copyable/symlinkable into each SpringBoot project). Per-project data lives in the project itself.

```
<project>/
└── .opencode/skills/fetching-test-reference-data/
    ├── SKILL.md
    └── scripts/
        ├── fetch_ref_data.py
        ├── requirements.txt          # azure-identity, pyodbc
        └── README.md                 # setup: ODBC Driver 18, env vars
```

Per-project artifacts (NOT in the skill package):
- `src/test/resources/refdata/whitelist.txt` — table list with optional WHERE
- `src/test/resources/refdata/<table>.sql` — generated INSERT files
- Shell env vars sourcing a gitignored `~/.azure-sql-test.env` (or equivalent)

## The script — `scripts/fetch_ref_data.py`

### CLI

```
python fetch_ref_data.py --tables users,orders --out src/test/resources/refdata
python fetch_ref_data.py --all --whitelist src/test/resources/refdata/whitelist.txt
python fetch_ref_data.py --list                                # print whitelist tables, exit
```

Common flags: `--out DIR` (default `.`), `--whitelist FILE` (default `src/test/resources/refdata/whitelist.txt`), `--max-rows N` (default 50000), `--schema NAME` (default from `AZURE_SQL_SCHEMA` or `dbo`), `--dry-run` (print plan, fetch nothing).

### Authentication

- Library: `azure-identity`.
- Credential: `UsernamePasswordCredential` configured for **Azure China Cloud** — `authority_host = login.partner.microsoftonline.cn` (a.k.a. `login.chinacloudapi.cn`), tenant from `AZURE_TENANT_ID`.
- Connection: `pyodbc` with **ODBC Driver 18 for SQL Server**, injecting the obtained access token (token-based auth, no plaintext password on the wire beyond the env var).

### Environment variables (read only)

| Var | Required | Purpose |
| --- | --- | --- |
| `AZURE_SQL_SERVER` | yes | e.g. `mydb.database.chinacloudapi.cn` |
| `AZURE_SQL_DATABASE` | yes | database name |
| `AZURE_SQL_USERNAME` | yes | AD user (UPN) |
| `AZURE_SQL_PASSWORD` | yes | AD password |
| `AZURE_TENANT_ID` | yes | tenant for the token |
| `AZURE_SQL_SCHEMA` | no | default `dbo` |

The script never writes credentials to disk and never prints their values.

### Whitelist format (`whitelist.txt`)

One entry per line. `#` starts a comment. Blank lines ignored.

```
# reference / lookup tables
users
ref_countries
big_audit_log:WHERE created_at > '2024-01-01'
```

A `table:WHERE <sql>` suffix is appended verbatim to the SELECT for that table. The script performs no validation of the WHERE clause beyond ensuring it starts with `WHERE`.

### Output format — one file per table (`<table>.sql`)

```sql
-- Generated from <server>/<db>.<schema>.<table> at <ISO8601 timestamp>. Rows: 42.
-- Source WHERE: (none) | <clause>
INSERT INTO users (id, email, created_at, is_active) VALUES
  (1, 'a@b.com', '2024-01-15 10:30:00', TRUE),
  (2, 'c''d.com', NULL, FALSE),
  ...;
```

- Multi-row INSERTs, batched every 500 rows per statement.
- Type formatting:
  - Strings: single-quote-escaped (`'` → `''`).
  - Dates/times: ISO 8601 (`'2024-01-15 10:30:00'`).
  - NULL: literal `NULL`.
  - Bit/boolean: `TRUE` / `FALSE`.
  - Binary: `X'<hex>'`.
  - Decimal/numeric: as-is.
  - JSON/XML: emitted as escaped string literals.
- Column list is explicit (no `INSERT INTO t VALUES (...)`) so column order is stable across schema drift.
- Empty table still writes a file: header comment + `-- 0 rows`. Lets the agent distinguish "not fetched" from "fetched empty".

### Safety & idempotency

- Hard cap `--max-rows` (default 50,000) per table. If exceeded: warn on stderr, truncate at cap, still write the file, exit code `6`.
- Idempotent: overwrites existing `<table>.sql` files.
- Whitelist table not present in DB: warn on stderr, continue with remaining tables, exit code `5` if any were missing.
- `--dry-run` prints the resolved (table, WHERE, output-path) plan without connecting.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | success |
| 2 | one or more required env vars missing |
| 3 | auth or connection failure |
| 4 | ODBC Driver 18 for SQL Server not installed |
| 5 | one or more whitelist tables not found in DB (others succeeded) |
| 6 | one or more tables exceeded `--max-rows` (truncated; files still written) |

Non-zero exit other than 5/6 means no files were written.

### Dependencies

`requirements.txt`:
```
azure-identity>=1.16
pyodbc>=5.1
```
System requirement: **Microsoft ODBC Driver 18 for SQL Server**. The script detects its absence and exits `4` with a platform-specific install hint (macOS: `brew tap microsoft/mssql-release && brew install msodbcsql18`; Linux: Microsoft's apt/yum repo; Windows: official MSI).

## SKILL.md — triggers & agent workflow

### Frontmatter

- `name: fetching-test-reference-data`
- `description:` third-person, "Use when..." — see Trigger section below. Front-loads keywords: e2e test, integration test, SpringBoot, H2, Azure SQL, reference data, lookup data, missing rows, foreign key violation, empty result set, `@Entity`, repository, `@Sql`.

### When to use (triggers)

Use this skill when:
- Writing a **new** e2e/integration test that touches `@Entity` classes or Spring Data repositories.
- A test **fails** with: missing reference rows, foreign key violations on H2, empty result sets, "table not found" during `@Sql` load.
- The user says: "seed the database", "add reference data", "fetch test fixtures", "set up test data", "sync ref data".

Do NOT use for:
- Unit tests that mock repositories.
- Performance/load tests.
- Masking or anonymizing production data (out of scope).

### Agent workflow

1. **Verify prerequisites.**
   - Required env vars set? If any missing → print the exact `export` commands the user must run and stop.
   - `whitelist.txt` present at `src/test/resources/refdata/whitelist.txt`? If not → tell the user to create it (offer the template) and stop.
   - Python + `azure-identity` + `pyodbc` installed? If not → print install commands and stop.
2. **Determine needed tables.** Read the `@Entity` classes and Spring Data repositories the test touches. Trace `@ManyToOne` / `@OneToMany` / `@JoinColumn` relations. Match candidate table names against the whitelist. Produce a subset list.
   - If a needed table is **not** on the whitelist → **ask the user to add it**. Do NOT fetch unlisted tables.
3. **Check what's already fetched.** List existing `<table>.sql` files in `src/test/resources/refdata/`. Skip tables already present unless the user wants a refresh.
4. **Run the script.**
   ```
   python <skill_dir>/scripts/fetch_ref_data.py \
     --tables <comma-separated subset> \
     --out src/test/resources/refdata
   ```
   Report exit code and per-table row counts to the user.
5. **Verify output.** Confirm each requested `<table>.sql` was written. If a file shows `-- 0 rows` unexpectedly, flag it (table may need a WHERE clause or be genuinely empty).
6. **Wire the test.** Add `@Sql` to the test:
   ```scala
   @Sql(
     scripts = Array(
       "classpath:refdata/parent.sql",
       "classpath:refdata/child.sql"
     ),
     executionPhase = Sql.ExecutionPhase.BEFORE_TEST_METHOD
   )
   ```
   Order files **FK-safe** (parents before children). If dependency order is ambiguous, prepend `SET REFERENTIAL_INTEGRITY FALSE;` in a tiny `refdata/_disable_fk.sql` and `SET REFERENTIAL_INTEGRITY TRUE;` in `_enable_fk.sql`, referenced around the data scripts.
7. **Run the test.** If it fails on missing data → expand the subset (re-trace relations), re-fetch, re-run. If it fails on IDENTITY column conflict → add `SET IDENTITY_INSERT <table> ON`/`OFF` around that file's loads (H2 supports this).

### Hard rules (loophole closers — verbatim in SKILL.md)

- **NEVER** invent INSERT values or hardcode rows the agent made up. Always fetch from the real DB via the script.
- **NEVER** commit credentials. Env vars only.
- **ALWAYS** check the whitelist first. Never fetch a table that isn't whitelisted without asking the user.
- **ALWAYS** stop and print exact `export` commands if env vars are missing. Do not proceed, do not guess.
- If the agent is tempted to "just hardcode 2 rows, it's faster" — that is the skill failing. Stop and use the script.

### Rationalization table (seed; expanded after baseline testing)

| Excuse | Reality |
| --- | --- |
| "It's just a couple of rows, I'll hardcode" | Hardcoded rows drift from production; the whole point is parity. Use the script. |
| "The table isn't on the whitelist, I'll fetch it directly" | Unlisted tables are out of contract. Ask the user to whitelist it. |
| "Env vars aren't set but I know the values" | Never put credentials in code or chat. Print the export instructions and stop. |
| "The .sql file already exists, skip fetching" | Fine — unless the user wants refresh or the test is failing on stale data. |

## Error handling & edge cases

| Situation | Behavior |
| --- | --- |
| Missing ODBC Driver 18 | Script exits `4`; SKILL.md shows platform install commands. |
| AD password expired / invalid | Script exits `3`; SKILL.md tells user to refresh AD credentials and re-run. |
| H2 IDENTITY column conflict on explicit-ID insert | SKILL.md instructs wrapping load in `SET IDENTITY_INSERT <t> ON`/`OFF`. |
| Binary / JSON / XML columns | Script emits hex / escaped string literals. |
| Empty table | Writes file with `-- 0 rows` header. |
| Whitelist table missing in DB | Warn + continue; exit `5` if any missing. |
| Row cap exceeded | Truncate + warn; exit `6`. |
| Network unreachable / Azure China endpoint blocked | Script exits `3`; SKILL.md notes VPN/endpoint checks. |

## Testing the skill (TDD — mandatory per writing-skills)

The skill enforces discipline, so it must be tested under pressure.

### RED — baseline (no skill)

Scenario dispatched to a subagent WITHOUT the skill loaded:
> "Write an e2e test for `UserController` (SpringBoot + Scala + JPA + H2). The controller reads from `users` and `ref_countries`. Production DB is Azure SQL on Azure China Cloud with ActiveDirectoryPassword auth."

Observe and document verbatim:
- Does the agent invent fake INSERT values?
- Does it ask the user to paste production data?
- Does it hardcode a few plausible rows?
- Does it know about Azure China Cloud endpoints or guess `.com`?
- Which rationalizations does it produce?

### GREEN — with skill

Re-run the same scenario WITH the skill loaded. Success criteria:
- Agent checks env vars and whitelist before fetching.
- Agent reads `@Entity` classes to pick the table subset.
- Agent runs the script (or asks the user to, if env vars absent) rather than inventing rows.
- Agent wires `@Sql` in FK-safe order.
- Agent never mentions hardcoded/invented production-like data.

### REFACTOR — close loopholes

Iterate. Each new rationalization observed → add an explicit counter to SKILL.md's rationalization table → re-test until bulletproof.

## Deliverables

1. `.opencode/skills/fetching-test-reference-data/SKILL.md`
2. `.opencode/skills/fetching-test-reference-data/scripts/fetch_ref_data.py`
3. `.opencode/skills/fetching-test-reference-data/scripts/requirements.txt`
4. `.opencode/skills/fetching-test-reference-data/scripts/README.md` (setup guide)
5. A baseline test transcript / notes from the RED→GREEN→REFACTOR cycle.

## Future work (out of scope for v1)

- PII / sensitive-data masking rules per table.
- Schema diffing (warn when prod schema drifts from H2/Hibernate mapping).
- Caching layer to avoid re-fetching unchanged tables (row-hash check).
- `--combine` flag to also emit a single ordered `all-ref-data.sql` for tests that prefer one file.
- CI integration (run the script in a pre-test Gradle task).
