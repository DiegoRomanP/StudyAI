from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Sequence

from app.pedagogy.stimuli import GraphPoint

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
_SAMPLES = 41


def _power(base: float, exponent: float) -> float:
    if abs(exponent) > _MAX_EXPONENT:
        raise ValueError("El exponente es demasiado grande.")
    return math.pow(base, exponent)


_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: _power,
}


def _evaluate(node: ast.expr, variables: dict[str, float], depth: int = 0) -> float:
    if depth > _MAX_DEPTH:
        raise ValueError("La expresión es demasiado profunda.")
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
            raise ValueError("La expresión usa elementos no permitidos.")
    if not math.isfinite(result):
        raise ValueError("La expresión produce un resultado no finito.")
    return result


def sample_function(
    expression: str, parameter: str, values: Sequence[float], x_min: float, x_max: float
) -> list[list[GraphPoint]]:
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
        xs = [float(x_min + (x_max - x_min) * index / (_SAMPLES - 1)) for index in range(_SAMPLES)]
        return [
            [GraphPoint(x=x, y=_evaluate(tree.body, {"x": x, parameter: float(value)})) for x in xs]
            for value in values
        ]
    except (SyntaxError, ArithmeticError, RecursionError, MemoryError) as error:
        raise ValueError("La expresión no se puede evaluar en el rango.") from error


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
