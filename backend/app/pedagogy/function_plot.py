from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Sequence

from app.pedagogy.stimuli import PlotPoint

_FUNCTIONS = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "exp": math.exp,
    "log": math.log,
    "sqrt": math.sqrt,
    "abs": abs,
}
_MAX_EXPRESSION = 80
_MAX_NODES = 80
_MAX_DEPTH = 20
_MAX_EXPONENT = 100
_MAX_WIDTH = 1000
_SAMPLES = 201


class _SafetyError(ValueError):
    pass


def _power(base: float, exponent: float) -> float:
    if abs(exponent) > _MAX_EXPONENT:
        raise _SafetyError("El exponente es demasiado grande.")
    return math.pow(base, exponent)


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: _power,
}


def _validate_ast(node: ast.expr, variables: set[str], depth: int = 0) -> None:
    if depth > _MAX_DEPTH:
        raise _SafetyError("La expresión es demasiado profunda.")
    depth += 1
    match node:
        case ast.Constant(value=value) if type(value) in (int, float):
            return
        case ast.Name(id=name) if name in variables:
            return
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            _validate_ast(operand, variables, depth)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATORS:
            _validate_ast(left, variables, depth)
            _validate_ast(right, variables, depth)
        case ast.Call(func=ast.Name(id=name), args=[argument], keywords=[]) if name in _FUNCTIONS:
            _validate_ast(argument, variables, depth)
        case _:
            raise _SafetyError("La expresión usa elementos no permitidos.")


def _evaluate(node: ast.expr, variables: dict[str, float], depth: int = 0) -> float:
    if depth > _MAX_DEPTH:
        raise _SafetyError("La expresión es demasiado profunda.")
    depth += 1
    match node:
        case ast.Constant(value=value) if type(value) in (int, float):
            result = float(value)
        case ast.Name(id=name) if name in variables:
            result = variables[name]
        case ast.UnaryOp(op=ast.USub(), operand=operand):
            result = -_evaluate(operand, variables, depth)
        case ast.BinOp(left=left, op=op, right=right) if type(op) in _OPERATORS:
            result = _OPERATORS[type(op)](
                _evaluate(left, variables, depth), _evaluate(right, variables, depth)
            )
        case ast.Call(func=ast.Name(id=name), args=[argument], keywords=[]) if name in _FUNCTIONS:
            result = _FUNCTIONS[name](_evaluate(argument, variables, depth))
        case _:
            raise _SafetyError("La expresión usa elementos no permitidos.")
    if not math.isfinite(result):
        raise ValueError("La expresión produce un resultado no finito.")
    return result


def _evaluate_or_none(node: ast.expr, variables: dict[str, float]) -> float | None:
    try:
        result = _evaluate(node, variables)
    except _SafetyError:
        raise
    except (ArithmeticError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    pos = q * (len(sorted_values) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (pos - lo) * (sorted_values[hi] - sorted_values[lo])


def _break_asymptotes(ys: list[float | None]) -> list[float | None]:
    finite_ys = sorted(y for y in ys if y is not None)
    if len(finite_ys) < _SAMPLES / 2:
        raise ValueError("La expresión no se puede evaluar en la mayor parte del rango.")
    span = _percentile(finite_ys, 0.95) - _percentile(finite_ys, 0.05)
    steps = sorted(
        abs(curr - prev)
        for prev, curr in zip(ys, ys[1:])
        if prev is not None and curr is not None
    )
    median_step = _percentile(steps, 0.5) if steps else 0.0
    threshold = max(1.5 * span, 10.0 * median_step, 1e-9)
    broken = list(ys)
    for index in range(1, len(broken)):
        prev_y = broken[index - 1]
        curr_y = broken[index]
        if (
            prev_y is not None
            and curr_y is not None
            and prev_y * curr_y < 0
            and abs(curr_y - prev_y) > threshold
        ):
            drop_index = index - 1 if abs(prev_y) >= abs(curr_y) else index
            broken[drop_index] = None
    return broken


def sample_function(
    expression: str, parameter: str, values: Sequence[float], x_min: float, x_max: float
) -> list[list[PlotPoint]]:
    if len(expression) > _MAX_EXPRESSION:
        raise ValueError("La expresión es demasiado larga.")
    if parameter == "x" or parameter in _FUNCTIONS:
        raise ValueError("El parámetro no puede ser x ni el nombre de una función.")
    try:
        if not 0 < x_max - x_min <= _MAX_WIDTH:
            raise ValueError("El rango de x debe ser creciente y de ancho máximo 1000.")
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > _MAX_NODES:
            raise ValueError("La expresión es demasiado grande.")
        _validate_ast(tree.body, {"x", parameter})
        xs = [float(x_min + (x_max - x_min) * index / (_SAMPLES - 1)) for index in range(_SAMPLES)]
        result: list[list[PlotPoint]] = []
        for value in values:
            param_value = float(value)
            ys = _break_asymptotes(
                [_evaluate_or_none(tree.body, {"x": x, parameter: param_value}) for x in xs]
            )
            result.append([PlotPoint(x=x, y=y) for x, y in zip(xs, ys)])
        return result
    except (SyntaxError, ArithmeticError, RecursionError, MemoryError) as error:
        raise ValueError("La expresión no se puede evaluar en el rango.") from error


def robust_y_domain(series: Sequence[Sequence[PlotPoint]]) -> tuple[float, float]:
    finite_ys = sorted(
        point.y
        for points in series
        for point in points
        if point.y is not None and math.isfinite(point.y)
    )
    if not finite_ys:
        raise ValueError("No hay valores finitos para calcular el dominio en y.")
    p5 = _percentile(finite_ys, 0.05)
    p25 = _percentile(finite_ys, 0.25)
    p75 = _percentile(finite_ys, 0.75)
    p95 = _percentile(finite_ys, 0.95)
    span = p95 - p5
    fence_pad = max(1.5 * (p75 - p25), 0.25 * span)
    lo = max(finite_ys[0], p5 - fence_pad)
    hi = min(finite_ys[-1], p95 + fence_pad)
    if hi <= lo:
        pad = max(1.0, abs(lo) * 0.1)
        return float(lo - pad), float(hi + pad)
    margin = (hi - lo) * 0.1
    return float(lo - margin), float(hi + margin)


_MAX_LATEX = 200
_LATEX_COMMAND = re.compile(r"\\([A-Za-z@]+|.)", re.S)
_BLOCKED_COMMANDS = frozenset({
    "href", "url", "includegraphics", "def", "gdef", "edef", "xdef", "let", "futurelet", "newcommand",
    "renewcommand", "providecommand", "newenvironment", "global", "long", "char", "csname", "endcsname",
    "catcode", "verb",
})


def check_latex(value: str) -> str:
    if len(value) > _MAX_LATEX:
        raise ValueError("La fórmula es demasiado larga.")
    commands = (command.lower() for command in _LATEX_COMMAND.findall(value))
    if "^^" in value or any(
        command in _BLOCKED_COMMANDS or command.startswith("html") or "@" in command
        for command in commands
    ):
        raise ValueError("La fórmula usa comandos LaTeX no permitidos.")
    return value
