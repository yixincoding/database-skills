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
