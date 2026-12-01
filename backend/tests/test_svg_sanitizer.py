import xml.etree.ElementTree as ET

import pytest

from app.pedagogy.svg_sanitizer import sanitize_svg


@pytest.mark.parametrize(
    "paint",
    [
        "url(https://evil.example/x",
        "url(#g) url(https://evil.example/x",
        "url(#g",
        "URL( https://evil.example/x",
        "url(#g https://evil.example/x)",
        "url(\"#g')",
        "uurl(#g)rl(https://evil.example/x",
        "u\\72l(https://evil.example/x)",
    ],
)
def test_a_url_that_is_not_a_complete_local_reference_is_dropped(paint):
    clean = sanitize_svg(f'<svg><rect fill="{paint.replace(chr(34), "&quot;")}" width="1"/></svg>')

    assert "fill" not in clean and 'width="1"' in clean


@pytest.mark.parametrize("paint", ["url(#g)", "url( '#g' )", 'url("#g") none', "URL(#g.1-a)"])
def test_a_complete_local_reference_is_kept(paint):
    clean = sanitize_svg(f'<svg><rect fill="{paint.replace(chr(34), "&quot;")}"/></svg>')

    assert "fill=" in clean


def nested(depth):
    return "<svg>" + "<g>" * (depth - 1) + "</g>" * (depth - 1) + "</svg>"


def test_nesting_up_to_the_limit_is_accepted():
    clean = sanitize_svg(nested(64))

    assert sanitize_svg(clean) == clean


@pytest.mark.parametrize("depth", [65, 2000])
def test_a_too_deeply_nested_svg_is_rejected(depth):
    with pytest.raises(ValueError):
        sanitize_svg(nested(depth))


def test_a_parser_overflow_is_rejected_as_an_invalid_svg(monkeypatch):
    def overflow(_markup):
        raise RecursionError

    monkeypatch.setattr(ET, "fromstring", overflow)
    with pytest.raises(ValueError):
        sanitize_svg("<svg/>")
