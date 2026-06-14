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

The agent's default instinct will be to hand-write a `data.sql` of fake rows. This skill exists to replace that — fetch real reference rows into per-table `.sql` files and wire them with `@Sql`.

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
| 2 | env vars missing OR invalid table/schema identifier | print the `export` commands (if env) or fix the whitelist/table name (if identifier); stop |
| 3 | auth/connection failure | tell user to refresh AD credentials / VPN, stop |
| 4 | ODBC driver missing | print install commands from `scripts/README.md`, stop |
| 5 | one or more tables not found | confirm table name + schema with user, fix whitelist |
| 6 | row cap exceeded | consider a WHERE clause; ask user to update whitelist |

## Hard rules (loophole closers)

- **NEVER** invent INSERT values or hardcode rows the agent made up. Always fetch via the script.
- **NEVER** author a `data.sql` (or any SQL resource) containing fabricated reference rows. Reference data is fetched into per-table files under `src/test/resources/refdata/<table>.sql` via the script and loaded with `@Sql`. Authoring `data.sql` by hand is the exact failure mode this skill replaces.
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
| "I'll hand-author the rows in `data.sql` so the assertions are stable" | Hand-authored rows drift from production the moment the real data changes. The script's output is equally stable (deterministic files on disk) AND stays in parity with production. Use the script. |
| "Skipping the real DB keeps the e2e suite hermetic and offline" | The fetch IS the hermetic-seeding mechanism: data comes from the real DB once, then lives as frozen `.sql` files that the test loads offline. Avoiding the fetch doesn't make the suite more hermetic — it makes the data fictional. |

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
