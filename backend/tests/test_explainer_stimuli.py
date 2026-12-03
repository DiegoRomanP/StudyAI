import math

import pytest
from pydantic import TypeAdapter, ValidationError

from app.pedagogy.function_plot import check_latex, sample_function
from app.pedagogy.stimuli import PlotPoint, Stimulus

STIMULUS = TypeAdapter(Stimulus)

VISUALS = {
    "explainer": (
        ("a", "b"),
        {
            "layout": "process",
            "nodes": [{"id": "a", "label": "Entrada"}, {"id": "b", "label": "Salida"}],
            "edges": [{"from_id": "a", "to_id": "b", "label": "produce"}],
        },
    ),
    "equation_steps": (
        ("l1", "l2"),
        {
            "lines": [
                {"id": "l1", "latex": r"2x = 4", "explanation": "Ecuación inicial"},
                {"id": "l2", "latex": r"x = \frac{4}{2}", "explanation": "Se divide entre 2"},
            ]
        },
    ),
    "function_plot": (
        ("0", "1"),
        {
            "expression": "a * x", "parameter": "a", "values": [1, 2], "x_min": 0, "x_max": 10,
            "x_label": "x", "y_label": "y",
        },
    ),
}


def _visual(kind: str, focus: tuple[str, str]) -> dict[str, object]:
    return {
        "id": "visual-1",
        "title": "Visual",
        "objective_ids": ["o1"],
        "origin": "generated_example",
        "kind": kind,
        "purpose": "Ver la relación",
        "steps": [{"focus": item, "caption": "Paso"} for item in focus],
        "text_alternative": "Descripción",
        **VISUALS[kind][1],
    }


def _sample(expression: str, x_min: float = 1, x_max: float = 2, parameter: str = "a"):
    return sample_function(expression, parameter, [1.0, 2.0], x_min, x_max)


@pytest.mark.parametrize("kind", VISUALS)
def test_visual_models_accept_a_valid_case_and_reject_unknown_focus(kind):
    focus = VISUALS[kind][0]
    assert STIMULUS.validate_python(_visual(kind, focus)).kind == kind
    with pytest.raises(ValidationError):
        STIMULUS.validate_python(_visual(kind, (focus[0], "missing")))


def test_sample_function_returns_one_series_of_201_points_per_value():
    series = sample_function("a * x ** 2 - 1", "a", [1, 2], -2, 2)

    assert [len(points) for points in series] == [201, 201]
    assert [(p.x, p.y) for p in (series[0][0], series[0][100], series[0][200])] == [(-2, 3), (0, -1), (2, 3)]
    assert series[1][200].y == 7
    assert all(
        isinstance(p, PlotPoint) and type(p.x) is float and type(p.y) is float
        for points in series
        for p in points
    )


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("sin(x)", math.sin(2)),
        ("cos(x)", math.cos(2)),
        ("tan(x)", math.tan(2)),
        ("exp(x)", math.exp(2)),
        ("log(x)", math.log(2)),
        ("sqrt(x)", math.sqrt(2)),
        ("abs(-x)", 2),
        ("(x + 1) / 2 - -x", 3.5),
        ("x ** 100", 2.0**100),
    ],
)
def test_sample_function_supports_the_allowed_operations(expression, expected):
    assert _sample(expression)[0][-1].y == pytest.approx(expected)


@pytest.mark.parametrize(
    "expression",
    [
        "x.real",
        "x.__class__.__mro__",
        "math.sin(x)",
        "x[0]",
        "eval('1')",
        "__import__('os')",
        "pow(x, 2)",
        "sin(x, 2)",
        "sin()",
        "sin(x=1)",
        "sin(*x)",
        "sin(**x)",
        "sin(x)(x)",
        "sin + x",
        "y + x",
        "pi * x",
        "__builtins__",
        "True + x",
        "'x' * 3",
        "b'1'",
        "1j * x",
        "None",
        "...",
        "+x",
        "~x",
        "not x",
        "x % 2",
        "x // 2",
        "x @ x",
        "x << 2",
        "x < 2",
        "x and 1",
        "x if x else 1",
        "lambda: x",
        "[x]",
        "(x, x)",
        "{x}",
        "(x := 1)",
        "f'{x}'",
        "x; x",
        "x = 1",
        "",
        "(" * 40 + "x",
        "x\x00",
    ],
)
def test_sample_function_rejects_anything_outside_the_allow_list(expression):
    with pytest.raises(ValueError):
        _sample(expression)


@pytest.mark.parametrize(
    "expression",
    [
        "9 ** 9 ** 9",
        "x ** 101",
        "x ** -101",
        "2 ** (x * 1000)",
        "(x * 10 ** 100) ** 100",
        "exp(x * 1000)",
        "1e999",
        "1 / 1e999",
        "x * 1e308 * 10",
        "1 / (x * 1e308 * 10)",
        "1 / (x - x)",
        "(x - x) ** -1",
        "log(x - x)",
        "log(-x)",
        "sqrt(-x)",
        "(-8 * x) ** (1 / 3)",
    ],
)
def test_sample_function_rejects_overflow_domain_and_non_finite_results(expression):
    with pytest.raises(ValueError):
        _sample(expression)


def _balanced(levels: int) -> str:
    return "-x" if levels == 0 else f"({_balanced(levels - 1)}+{_balanced(levels - 1)})"


@pytest.mark.parametrize(
    "expression",
    ["x" + "+x" * 21, "-" * 30 + "x", _balanced(4), "x" + " " * 79 + "+x"],
    ids=["deep-sum", "deep-negation", "large-tree", "long-text"],
)
def test_sample_function_rejects_long_deep_or_large_expressions(expression):
    with pytest.raises(ValueError):
        _sample(expression)


@pytest.mark.parametrize("parameter", ["x", "sin", "abs"])
def test_sample_function_rejects_a_clashing_parameter(parameter):
    with pytest.raises(ValueError):
        _sample("x", parameter=parameter)


@pytest.mark.parametrize(
    ("x_min", "x_max"),
    [
        (0, 0),
        (2, 1),
        (0, 1000.5),
        (float("nan"), 1),
        (0, float("inf")),
        (float("-inf"), 0),
        (float("inf"), float("inf")),
        (10**400, 10**400 + 1),
    ],
)
def test_sample_function_rejects_an_invalid_range(x_min, x_max):
    with pytest.raises(ValueError):
        _sample("x", x_min, x_max)


@pytest.mark.parametrize(
    "latex",
    [
        r"x = \frac{-b \pm \sqrt{b^{2} - 4ac}}{2a}",
        r"\begin{aligned} a &< b \\ c &> d \end{aligned}",
        r"\Longrightarrow \lim_{x \to 0} \text{definida}",
        r"a \\url b \% \{ \}",
        "x" * 200,
    ],
)
def test_check_latex_accepts_ordinary_math(latex):
    assert check_latex(latex) == latex


@pytest.mark.parametrize(
    "latex",
    [
        r"\href{https://example.com}{x}",
        r"\url{https://example.com}",
        r"\includegraphics{a.png}",
        r"\htmlClass{a}{x}",
        r"\htmlId{a}{x}",
        r"\htmlStyle{color:red}{x}",
        r"\htmlData{a=1}{x}",
        r"\html@mathml{x}{y}",
        r"\def\a{x}",
        r"\gdef\a{x}",
        r"\edef\a{x}",
        r"\xdef\a{x}",
        r"\let\a\href",
        r"\futurelet\a\b\c",
        r"\newcommand{\a}{x}",
        r"\renewcommand{\a}{x}",
        r"\providecommand{\a}{x}",
        r"\global\def\a{x}",
        r"\long\def\a{x}",
        r'\char"5C',
        r"\@char{92}",
        r"\csname href\endcsname{a}{x}",
        r"\catcode`\|=0",
        r"\verb\abc\\href{a}{x}",
        r"\HREF{a}{x}",
        r"\Url{a}",
        r"\href {a}{x}",
        "\\href\n{a}{x}",
        r"x + \\\href{a}{x}",
        r"^^5chref{a}{x}",
        "x" * 201,
    ],
)
def test_check_latex_rejects_unsafe_commands_and_long_text(latex):
    with pytest.raises(ValueError):
        check_latex(latex)
    data = _visual("equation_steps", ("l1", "l2"))
    data["lines"] = [{**data["lines"][0], "latex": latex}, data["lines"][1]]
    with pytest.raises(ValidationError):
        STIMULUS.validate_python(data)
