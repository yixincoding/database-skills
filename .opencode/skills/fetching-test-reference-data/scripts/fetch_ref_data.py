"""fetch_ref_data.py — fetch reference tables from Azure SQL (Azure China Cloud)
into H2-compatible INSERT files for SpringBoot e2e tests.

See SKILL.md for the agent workflow that drives this script.
"""
import argparse
import datetime
import decimal
import itertools
import math
import os
import re
import sys


REQUIRED_ENV = [
    "AZURE_SQL_SERVER",
    "AZURE_SQL_DATABASE",
    "AZURE_SQL_USERNAME",
    "AZURE_SQL_PASSWORD",
    "AZURE_TENANT_ID",
]

INSERT_BATCH = 500


_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validate_identifier(name, kind="table"):
    """Reject anything that isn't a plain SQL identifier.

    Reference/lookup table and schema names are simple identifiers in practice.
    Rejecting garbage here prevents bizarre SQL errors and injection via
    bracket-quoting (T-SQL escapes ] as ]], which we don't do).
    """
    if not name or not name.strip():
        raise ValueError(f"blank {kind} name")
    if not _IDENT_RE.match(name):
        raise ValueError(f"invalid {kind} name: {name!r}")
    return name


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
                validate_identifier(table)
                entries.append((table, rest))
            else:
                validate_identifier(line)
                entries.append((line, None))
    return entries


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
        result = []
        for n in names:
            validate_identifier(n)
            if n not in wl:
                print(f"WARNING: {n} is not in whitelist; fetching with no WHERE clause.",
                      file=sys.stderr)
            result.append((n, wl.get(n)))
        return result
    return None  # signals "no table mode"


def main(argv=None):
    args = _build_parser().parse_args(argv)

    if args.list:
        for table, where in parse_whitelist(args.whitelist):
            print(f"{table}\t{where or ''}")
        return 0

    try:
        entries = _resolve_entries(args)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if entries is None:
        _build_parser().error("must specify one of --tables, --all, or --list")

    if args.dry_run:
        for table, where in entries:
            print(f"WOULD FETCH {table} WHERE={where or '(none)'} "
                  f"-> {os.path.join(args.out, table + '.sql')}")
        return 0

    # ---- real run ----

    try:
        cfg = validate_env()
    except MissingEnvError as exc:
        print("ERROR: missing required env vars: " + ", ".join(exc.missing), file=sys.stderr)
        print("Export these before running:", file=sys.stderr)
        for k in REQUIRED_ENV:
            print(f"  export {k}=...", file=sys.stderr)
        return 2

    driver = detect_odbc_driver()
    if driver is None:
        print("ERROR: ODBC Driver 18 for SQL Server not found.", file=sys.stderr)
        print("Install it:", file=sys.stderr)
        print("  macOS: brew tap microsoft/mssql-release && brew install msodbcsql18", file=sys.stderr)
        print("  Linux/Windows: https://learn.microsoft.com/sql/connect/odbc/download-odbc-driver-for-sql-server", file=sys.stderr)
        return 4

    schema = args.schema or cfg["schema"]
    try:
        validate_identifier(schema, kind="schema")
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    os.makedirs(args.out, exist_ok=True)

    try:
        token = get_access_token(cfg)
    except Exception as exc:
        print(f"ERROR: failed to obtain Azure access token: {exc}", file=sys.stderr)
        return 3

    exit_code = 0
    missing_tables = []
    truncated_tables = []
    for table, where in entries:
        try:
            conn = build_connection(cfg["server"], cfg["database"], token, driver)
        except Exception as exc:
            print(f"ERROR: failed to connect to Azure SQL: {exc}", file=sys.stderr)
            return 3
        try:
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
    elif truncated_tables:
        exit_code = 6
    return exit_code


if __name__ == "__main__":
    import sys as _sys
    _sys.exit(main())
