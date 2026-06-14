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
