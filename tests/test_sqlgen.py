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
