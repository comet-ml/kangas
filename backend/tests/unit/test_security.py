# -*- coding: utf-8 -*-
"""
Regression tests for sandbox escapes via eval of untrusted text
(GitHub issue #132, CWE-95).
"""

import pytest

from kangas.server.queries import ListComprehension
from kangas.server.utils import (
    create_markdown_button,
    parse_args_kwargs,
    process_about,
    safe_compile,
    safe_env,
)

# Reaches the real builtins via attribute access only; no name lookup
ESCAPE = (
    "[c for c in ().__class__.__base__.__subclasses__() "
    "if c.__name__=='_wrap_close'][0].__init__.__globals__['__builtins__']"
)


def test_parse_args_kwargs_literals():
    args, kwargs = parse_args_kwargs(
        '"x.datagrid", filter="{\'score\'} > 0.5", rows=10, descending=True'
    )
    assert args == ("x.datagrid",)
    assert kwargs == {
        "filter": "{'score'} > 0.5",
        "rows": 10,
        "descending": True,
    }


@pytest.mark.parametrize(
    "params",
    [
        ESCAPE,
        ESCAPE + ', filter="`"',
        "__import__('os')",
        "open('/etc/passwd')",
        "*[1, 2]",
        "**{'filter': 'x'}",
        "filter=().__class__",
    ],
)
def test_parse_args_kwargs_rejects_code(params):
    with pytest.raises((ValueError, SyntaxError)):
        parse_args_kwargs(params)


def test_create_markdown_button_ignores_code():
    assert create_markdown_button("http://localhost/", "dg", ESCAPE) == ""


def test_create_markdown_button_literal():
    html = create_markdown_button(
        "http://localhost/", "dg", "filter=\"{'score'} > 0.5\""
    )
    assert "Show DataGrid" in html
    assert "filter=" in html


def test_process_about_poc(tmp_path):
    # Payload from the issue, writing to a marker file
    marker = tmp_path / "pwned.txt"
    gadget = (
        "(b:=[c for c in ().__class__.__base__.__subclasses__() "
        "if c.__name__=='_wrap_close'][0].__init__.__globals__['__builtins__'])"
        "['exec'](\"open(%r,'w').write('x')\", {'__builtins__': b})" % str(marker)
    )
    fence = "`" * 3
    about = (
        "# Shared\n\n"
        + fence
        + "python\ndg.show("
        + gadget
        + ', filter="`")\n'
        + fence
        + "\n"
    )
    process_about("http://localhost/", "dg", about)
    assert not marker.exists()


@pytest.mark.parametrize(
    "source",
    [
        ESCAPE,
        "x.__class__",
        "__builtins__",
        "(y for y in []).gi_frame.f_globals",
        "'{0.__class__}'.format(x)",
    ],
)
def test_safe_compile_rejects_escapes(source):
    with pytest.raises((ValueError, SyntaxError)):
        safe_compile(source)


def test_safe_compile_allows_normal_expressions():
    env = safe_env(x={"label": "cat", "score": 0.9})
    assert eval(safe_compile("x['label'] == 'cat'"), env) is True
    assert eval(safe_compile("round(x['score'] * 10)"), env) == 9
    assert eval(safe_compile("len([v for v in range(3)])"), env) == 3


def test_list_comprehension_escape_fails():
    # Filter-generated SQL calls this with user-supplied expressions
    with pytest.raises(ValueError):
        ListComprehension(ESCAPE, "x", '[{"a": 1}]', "")
    with pytest.raises(ValueError):
        ListComprehension("x", "x", '[{"a": 1}]', ESCAPE)


def test_list_comprehension_normal():
    result = ListComprehension(
        "x[&#39;a&#39;]", "x", '[{"a": 1}, {"a": 2}]', "x[&#39;a&#39;] > 1"
    )
    assert result == "[2]"
