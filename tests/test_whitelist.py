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


def test_rejects_invalid_table_name(tmp_path):
    import pytest
    p = tmp_path / "bad.txt"
    p.write_text("good\nev!l\n")
    with pytest.raises(ValueError) as ei:
        f.parse_whitelist(str(p))
    assert "ev!l" in str(ei.value)


def test_rejects_blank_table_name(tmp_path):
    import pytest
    p = tmp_path / "bad.txt"
    p.write_text(":WHERE 1=1\n")
    with pytest.raises(ValueError) as ei:
        f.parse_whitelist(str(p))
    assert "blank" in str(ei.value).lower() or "empty" in str(ei.value).lower()
