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
