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
