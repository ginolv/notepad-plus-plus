"""Unit tests for the GDB/MI protocol helpers (core/debug_protocol.py)."""
from __future__ import annotations

from npp.core import debug_protocol as mi


def test_escape_mi_quoted():
    assert mi.escape_mi_quoted("plain") == "plain"
    assert mi.escape_mi_quoted('a"b') == 'a\\"b'
    assert mi.escape_mi_quoted("a\\b") == "a\\\\b"
    assert mi.escape_mi_quoted('a"b\\c') == 'a\\"b\\\\c'


def test_format_mi_command():
    assert mi.format_mi_command(7, "-break-insert \"x.c:5\"") == b'7-break-insert "x.c:5"\n'
    assert mi.format_mi_command(1, "-exec-continue") == b"1-exec-continue\n"


def test_is_result_line():
    assert mi.is_result_line("7^done,value=\"5\"", 7)
    assert not mi.is_result_line("7^done,value=\"5\"", 8)
    assert not mi.is_result_line("*stopped,reason=\"x\"", 7)


def test_is_error_class():
    assert mi.is_error_class("error")
    assert not mi.is_error_class("done")
    assert not mi.is_error_class("running")


def test_parse_mi_result_simple():
    assert mi.parse_mi_result("3^done") == ("done", {})


def test_parse_mi_result_with_results():
    klass, results = mi.parse_mi_result('3^done,value="42",ok=1')
    assert klass == "done"
    assert results == {"value": "42", "ok": "1"}


def test_parse_mi_result_nested_list():
    klass, results = mi.parse_mi_result(
        '3^done,variables=[{name="x",value="5"},{name="y",value="42"}]'
    )
    assert klass == "done"
    assert results["variables"] == [
        {"name": "x", "value": "5"},
        {"name": "y", "value": "42"},
    ]


def test_parse_mi_result_nested_tuple():
    klass, results = mi.parse_mi_result('2^done,bkpt={number="1",file="a.c",line="5"}')
    assert klass == "done"
    assert results["bkpt"] == {"number": "1", "file": "a.c", "line": "5"}


def test_parse_mi_result_rejects_async_records():
    assert mi.parse_mi_result('*stopped,reason="breakpoint-hit"') is None
    assert mi.parse_mi_result('=thread-created,id="1"') is None
    assert mi.parse_mi_result('~"some console output\\n"') is None


def test_parse_mi_result_handles_escapes():
    klass, results = mi.parse_mi_result('5^done,msg="No symbol \\"z\\" in context."')
    assert results["msg"] == 'No symbol "z" in context.'


def test_parse_async_record():
    kind, results = mi.parse_async_record('*stopped,reason="end-stepping-range"')
    assert kind == "*stopped"
    assert results == {"reason": "end-stepping-range"}


def test_extract_quoted_value():
    assert mi.extract_quoted_value('5^done,value="42"') == "42"
    assert mi.extract_quoted_value('5^done,value="hello world"') == "hello world"
    assert mi.extract_quoted_value("5^done,no-value") is None


def test_extract_error_message():
    # raw capture (C++ match.captured(1) behaviour) -- no unescaping here.
    message = mi.extract_error_message('9^error,msg="No symbol \\"z\\" in current context."')
    assert message == 'No symbol \\"z\\" in current context.'
    assert mi.extract_error_message("5^done") is None


def test_parse_stack_variables_structured():
    response = '3^done,variables=[{name="x",value="5"},{name="y",value="42"}]\n'
    assert mi.parse_stack_variables(response) == [("x", "5"), ("y", "42")]


def test_parse_stack_variables_no_variables():
    assert mi.parse_stack_variables('1^done') == []


def test_parse_stack_variables_error_class():
    assert mi.parse_stack_variables('7^error,msg="bad"') == []


def test_parse_stack_variables_regex_fallback():
    response = '1^done,frame={}\nfoo: name="a" value="1"\n'
    assert mi.parse_stack_variables(response, limit=10) == [("a", "1")]


def test_parse_breakpoint_hit():
    response = '*stopped,reason="breakpoint-hit",bkpt={number="1",file="a.c",line="5"}'
    assert mi.parse_breakpoint_hit(response) == ("a.c", 5)


def test_parse_breakpoint_hit_absent():
    assert mi.parse_breakpoint_hit('*stopped,reason="exited"') is None
    assert mi.parse_breakpoint_hit("3^running") is None


def test_parse_stop_reason():
    assert mi.parse_stop_reason('*stopped,reason="end-stepping-range"') == "end-stepping-range"
    assert mi.parse_stop_reason("3^running") is None
