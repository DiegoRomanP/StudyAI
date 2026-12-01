import pytest

from app.pedagogy.stimuli import validate_stimuli
from app.pedagogy.svg_sanitizer import check_lesson_visual, sanitize_svg

STEPS = ["uno", "dos"]


def drawing(body="", view_box="0 0 400 240", extra=""):
    return (
        f"<svg viewBox='{view_box}'><g id='uno'><circle cx='50' cy='50' r='20'/>{body}</g>"
        f"<g id='dos'><rect x='100' y='30' width='40' height='40'/></g>{extra}</svg>"
    )


def animation(**attributes):
    values = {"attributeName": "r", "from": "10", "to": "20", "dur": "2s"} | attributes
    return "<animate " + " ".join(f"{key}='{value}'" for key, value in values.items()) + "/>"


def test_safe_animation_survives_sanitizing_and_is_idempotent():
    markup = drawing(
        animation(repeatCount="2", begin="0.5s", fill="freeze")
        + "<animateTransform attributeName='transform' type='rotate' from='0' to='90' dur='1s'/>"
        + "<animateMotion path='M0 0 L10 0' dur='1s'/>"
    )
    clean = sanitize_svg(markup)

    for kept in ("<animate ", "<animateTransform", "<animateMotion", 'repeatCount="2"', 'begin="0.5s"'):
        assert kept in clean
    assert sanitize_svg(clean) == clean


@pytest.mark.parametrize(
    "payload",
    [
        "<script>alert(1)</script>",
        "<set attributeName='r' to='9'/>",
        animation(attributeName="href", to="javascript:alert(1)"),
        animation(attributeName="onclick"),
        animation(begin="uno.click"),
        animation(repeatCount="indefinite"),
        animation(dur="indefinite"),
        animation(attributeName="fill", values="red;url(https://evil.example/x)"),
        animation(attributeName="fill", values="red;u\\72l(https://evil.example/x)"),
        animation(href="#uno", onbegin="alert(1)"),
        "<animateMotion dur='1s'><mpath href='#dos'/></animateMotion>",
    ],
)
def test_sanitizer_removes_every_unsafe_animation_part(payload):
    clean = sanitize_svg(drawing(payload))

    for banned in ("script", "<set", "href", "onclick", "onbegin", "click", "indefinite", "evil", "mpath"):
        assert banned not in clean


def test_a_valid_animated_visual_gets_a_white_background_and_dark_text():
    markup = drawing(animation() + "<text x='10' y='20' fill='#ffffff' font-size='6'>Núcleo</text>")
    checked = check_lesson_visual(markup, STEPS)

    assert 'width="400" height="240" fill="#ffffff"' in checked
    assert 'fill="#101a30"' in checked and 'font-size="12"' in checked
    assert check_lesson_visual(checked, STEPS) == checked
    assert sanitize_svg(checked) == checked


def test_a_static_visual_needs_no_steps():
    assert "<circle" in check_lesson_visual(drawing(), [])


@pytest.mark.parametrize(
    ("markup", "steps"),
    [
        (drawing(view_box="0 0 800 240"), []),
        (drawing(view_box="0 0 400 500"), []),
        (drawing(extra="<circle cx='1' cy='1' r='1'/>" * 39), []),
        (drawing(extra="<text x='1' y='20'>a</text>" * 13), []),
        (drawing(extra=f"<desc>{'x' * 8000}</desc>"), []),
        (drawing(animation()), []),
        (drawing(animation(dur="9s")), STEPS),
        (drawing(animation(repeatCount="4")), STEPS),
        (drawing(animation(dur="indefinite")), STEPS),
        (drawing(), ["uno"]),
        (drawing(), ["uno", "tres"]),
        (drawing(), ["uno", "uno"]),
        (drawing("<g id='tres'/>"), ["uno", "tres"]),
    ],
)
def test_a_visual_outside_the_criteria_is_rejected(markup, steps):
    with pytest.raises(ValueError):
        check_lesson_visual(markup, steps)


def test_a_lesson_stored_before_steps_still_validates():
    stored = {
        "id": "viejo", "kind": "svg", "title": "Antiguo", "objective_ids": ["a"], "origin": "generated_example",
        "svg": drawing(extra=f"<desc>{'x' * 15000}</desc>", view_box="0 0 900 900"),
        "text_alternative": "Dibujo guardado.",
    }
    (stimulus,) = validate_stimuli([stored], {}, {"a"})

    assert stimulus.steps == [] and stimulus.purpose is None


@pytest.mark.parametrize("count", [1, 6])
def test_steps_must_be_between_two_and_five(count):
    data = {
        "id": "paso", "kind": "svg", "title": "Pasos", "objective_ids": ["a"], "origin": "generated_example",
        "svg": drawing(), "text_alternative": "Pasos.",
        "steps": [{"group_id": f"g{index}", "caption": "Paso"} for index in range(count)],
    }
    with pytest.raises(ValueError):
        validate_stimuli([data], {}, {"a"})
