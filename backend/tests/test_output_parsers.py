"""Unit tests for the safe LLM JSON parser."""

import pytest

from app.core.exceptions import LLMError
from app.llm.output_parsers import parse_llm_json


def test_parses_clean_json():
    assert parse_llm_json('{"a": 1, "b": "x"}') == {"a": 1, "b": "x"}


def test_strips_markdown_fences():
    raw = 'Claro, aquí tienes:\n```json\n{"topics": [1, 2]}\n```\n¡Listo!'
    assert parse_llm_json(raw) == {"topics": [1, 2]}


def test_repairs_trailing_commas():
    assert parse_llm_json('{"a": [1, 2,], "b": 3,}') == {"a": [1, 2], "b": 3}


def test_raises_on_unrecoverable_output():
    with pytest.raises(LLMError):
        parse_llm_json("esto no es json en absoluto")


def test_raises_on_empty():
    with pytest.raises(LLMError):
        parse_llm_json("")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (r'{"latex": "\sqrt{x}"}', {"latex": r"\sqrt{x}"}),
        (r'{"latex": "\alpha + \left(x\right)"}', {"latex": "\\alpha + \\left(x\right)"}),
        (r'{"latex": "\Big(x\Bigg) \Rightarrow \Re(z)"}', {"latex": r"\Big(x\Bigg) \Rightarrow \Re(z)"}),
        (r'{"latex": "\(x^2\)"}', {"latex": r"\(x^2\)"}),
        (r'{"latex": "\uparrow"}', {"latex": r"\uparrow"}),
        (r'{"latex": "\\sqrt{x}", "ok": "\alpha"}', {"latex": r"\sqrt{x}", "ok": r"\alpha"}),
        (r'{"a": "\sqrt{2}", "b": "\u00e1",}', {"a": r"\sqrt{2}", "b": "á"}),
        (
            r'{"s": "Hola \"mundo\"\n\\sqrt{x}\t\u00e1\left(",}',
            {"s": 'Hola "mundo"\n\\sqrt{x}\tá\\left('},
        ),
    ],
)
def test_repairs_invalid_json_escapes_preserving_valid_escapes(raw, expected):
    assert parse_llm_json(raw) == expected
