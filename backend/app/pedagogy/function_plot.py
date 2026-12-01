from __future__ import annotations

from collections.abc import Sequence

from app.pedagogy.stimuli import GraphPoint


def sample_function(
    expression: str, parameter: str, values: Sequence[float], x_min: float, x_max: float
) -> list[list[GraphPoint]]:
    raise NotImplementedError


def check_latex(value: str) -> str:
    raise NotImplementedError
