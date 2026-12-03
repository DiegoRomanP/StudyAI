import pytest
from pydantic import ValidationError

from app.pedagogy.function_plot import check_latex
from app.pedagogy.latex import (
    normalize_latex,
    restore_latex_escapes,
    restore_latex_escapes_in_markdown,
)
from app.pedagogy.stimuli import CaseStimulus, EquationLine


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("\x0crac{1}{2}", r"\frac{1}{2}"),
        ("\x0corall x", r"\forall x"),
        ("\x0clat", r"\flat"),
        ("\x0crown", r"\frown"),
        ("a \x09imes b", r"a \times b"),
        ("\x09ext{hola}", r"\text{hola}"),
        ("\x09extbf{x} \x09extit{y} \x09extrm{z}", r"\textbf{x} \textit{y} \textrm{z}"),
        ("\x09extsf{a} \x09exttt{b} \x09extstyle", r"\textsf{a} \texttt{b} \textstyle"),
        ("\x09heta + \x09au", r"\theta + \tau"),
        ("x \x09o 0", r"x \to 0"),
        ("\x09an(x) + \x09anh(x)", r"\tan(x) + \tanh(x)"),
        ("\x09op \x09riangle \x09ilde{x} \x09herefore \x09frac{1}{2}", r"\top \triangle \tilde{x} \therefore \tfrac{1}{2}"),
        ("a \x0aeq b", r"a \neq b"),
        ("a \x0ae b", r"a \ne b"),
        ("\x0aabla f + \x0au", r"\nabla f + \nu"),
        ("\x0aatural \x0aeg x \x0ai A \x0aotin B \x0aot =", r"\natural \neg x \ni A \notin B \not ="),
        ("a \x0aleq b \x0ageq c \x0aormalsize \x0aolimits", r"a \nleq b \ngeq c \normalsize \nolimits"),
        ("\x08eta + \x08inom{n}{k} + \x08ar{x}", r"\beta + \binom{n}{k} + \bar{x}"),
        ("\x08egin{aligned} x \x08ullet y \x08mod 2 \x08ot \x08owtie \x08oxplus", r"\begin{aligned} x \bullet y \bmod 2 \bot \bowtie \boxplus"),
        ("\x08ig( \x08igg(", r"\big( \bigg("),
        ("\x08igcap \x08igcup \x08igoplus \x08igotimes \x08igcirc", r"\bigcap \bigcup \bigoplus \bigotimes \bigcirc"),
        ("\x08oldsymbol{v} \x08race \x08rack", r"\boldsymbol{v} \brace \brack"),
        ("\x0dight) \x0dightarrow \x0dho", r"\right) \rightarrow \rho"),
        ("\x0dangle \x0dceil \x0dfloor \x0dbrace \x0dm", r"\rangle \rceil \rfloor \rbrace \rm"),
    ],
)
def test_restore_latex_escapes_recovers_katex_commands(raw, expected):
    restored = restore_latex_escapes(raw)
    assert restored == expected
    assert restore_latex_escapes(restored) == restored


@pytest.mark.parametrize(
    "raw",
    [
        "\nnuevo",
        "\nx=1",
        "\r\n",
        "\ttexto",
        "\bnotacommand",
        "\ffalso",
        r"\frac{1}{2}",
    ],
)
def test_restore_latex_escapes_leaves_non_commands_and_valid_latex_untouched(raw):
    assert restore_latex_escapes(raw) == raw


def test_restore_latex_escapes_in_markdown_targets_only_math_spans():
    md = (
        "Texto fuera \x0crac{1}{2} y \x09imes.\n"
        "Inline $\x0crac{1}{2} + \x08eta$ y bloque:\n"
        "$$\n"
        "x=1\n"
        "\x0dightarrow y\n"
        "$$\n"
        "$$\nx=1$$"
    )
    expected = (
        "Texto fuera \x0crac{1}{2} y \x09imes.\n"
        "Inline $\\frac{1}{2} + \\beta$ y bloque:\n"
        "$$\n"
        "x=1\n"
        "\\rightarrow y\n"
        "$$\n"
        "$$\nx=1$$"
    )
    restored = restore_latex_escapes_in_markdown(md)
    assert restored == expected
    assert restore_latex_escapes_in_markdown(restored) == restored


def test_restore_latex_escapes_in_markdown_respects_escaped_dollars_and_code():
    md = (
        "Precio \\$5 y $\x0crac{a}{b} \\$ \x09imes c$.\n"
        "`$\x0crac{1}{2}$`\n"
        "```tex\n$\x0crac{1}{2}$\n```\n"
    )
    expected = (
        "Precio \\$5 y $\\frac{a}{b} \\$ \\times c$.\n"
        "`$\x0crac{1}{2}$`\n"
        "```tex\n$\x0crac{1}{2}$\n```\n"
    )
    assert restore_latex_escapes_in_markdown(md) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2x = 4", "2x = 4"),
        (r"x = \frac{4}{2}", r"x = \frac{4}{2}"),
        ("$x^2 + 1$", "x^2 + 1"),
        ("  $$ \n x = \\frac{1}{2} \n $$  ", r"x = \frac{1}{2}"),
        (r"\[ x = \frac{1}{2} \]", r"x = \frac{1}{2}"),
        (r"\( x = \frac{1}{2} \)", r"x = \frac{1}{2}"),
        (r"  $ \( x + 1 \) $  ", "x + 1"),
        (r"$$\text{precio } \$5$$", r"\text{precio } \$5"),
    ],
)
def test_normalize_latex_strips_outer_delimiters_and_preserves_pure_math(raw, expected):
    normalized = normalize_latex(raw)
    assert normalized == expected
    assert normalize_latex(normalized) == normalized


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "Si $x > 0$, entonces $x^2 > 0$",
            r"\text{Si } x > 0 \text{, entonces } x^2 > 0",
        ),
        (
            r"Si \(x > 0\), entonces \(x^2 > 0\)",
            r"\text{Si } x > 0 \text{, entonces } x^2 > 0",
        ),
        (
            "$x > 0$ o $x < -1$",
            r"x > 0 \text{ o } x < -1",
        ),
        (
            "Para $x = 1$.",
            r"\text{Para } x = 1 \text{.}",
        ),
    ],
)
def test_normalize_latex_converts_mixed_prose_and_inline_math(raw, expected):
    normalized = normalize_latex(raw)
    assert normalized == expected
    assert "$" not in normalized
    assert r"\(" not in normalized
    assert r"\)" not in normalized
    assert normalize_latex(normalized) == normalized


@pytest.mark.parametrize(
    "unsafe",
    [
        r"$\href{https://example.com}{x}$",
        r"\(\url{https://example.com}\)",
        r"\href{https://example.com}{x} y $a = 1$",
    ],
)
def test_normalize_latex_does_not_bypass_check_latex(unsafe):
    with pytest.raises(ValueError):
        check_latex(normalize_latex(unsafe))


def test_stimuli_integration_restores_and_normalizes_latex():
    line = EquationLine(id="l1", latex="$\x0crac{1}{2} \x09imes x$", explanation="Paso")
    assert line.latex == r"\frac{1}{2} \times x"

    with pytest.raises(ValidationError):
        EquationLine(id="l2", latex=r"$\href{https://example.com}{x}$", explanation="Malo")

    case = CaseStimulus(
        id="c1",
        title="Caso",
        objective_ids=["o1"],
        origin="generated_example",
        kind="case",
        body_markdown="Sea $\x0crac{1}{2}$ y\n$$\nx=1$$",
    )
    assert case.body_markdown == "Sea $\\frac{1}{2}$ y\n$$\nx=1$$"
