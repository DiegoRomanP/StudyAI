import math

import pytest

from app.pedagogy.function_plot import robust_y_domain, sample_function
from app.pedagogy.stimuli import PlotPoint


def test_sample_function_returns_201_plot_points_per_value():
    series = sample_function("a * x ** 2 - 1", "a", [1, 2], -2, 2)

    assert [len(points) for points in series] == [201, 201]
    assert all(isinstance(point, PlotPoint) for points in series for point in points)
    assert [(p.x, p.y) for p in (series[0][0], series[0][100], series[0][200])] == [
        (-2.0, 3.0),
        (0.0, -1.0),
        (2.0, 3.0),
    ]
    assert series[1][200].y == 7.0


def test_sample_function_cuts_tan_asymptotes_and_bounds_y_domain():
    [points] = sample_function("tan(x)", "a", [1], -5, 5)
    y_min, y_max = robust_y_domain([points])

    assert len(points) == 201
    assert any(point.y is None for point in points)
    for prev_pt, curr_pt in zip(points, points[1:]):
        if prev_pt.y is not None and curr_pt.y is not None and prev_pt.y * curr_pt.y < 0:
            assert abs(curr_pt.y - prev_pt.y) < 5.0
    assert -20.0 <= y_min < -2.0
    assert 2.0 < y_max <= 20.0


def test_sample_function_handles_one_over_x_zero_and_shifted_asymptote():
    [centered] = sample_function("1 / x", "a", [1], -5, 5)
    assert centered[100].x == 0.0
    assert centered[100].y is None
    y_min, y_max = robust_y_domain([centered])
    assert -10.0 <= y_min < -1.0
    assert 1.0 < y_max <= 10.0

    [shifted] = sample_function("1 / (x - 0.01)", "a", [1], -5, 5)
    assert any(point.y is None for point in shifted)
    for prev_pt, curr_pt in zip(shifted, shifted[1:]):
        if prev_pt.y is not None and curr_pt.y is not None and prev_pt.y * curr_pt.y < 0:
            assert abs(curr_pt.y - prev_pt.y) < 5.0


def test_robust_y_domain_tames_exp_tail_and_preserves_bounded_endpoints():
    exp_series = sample_function("exp(x)", "a", [1], -5, 20)
    exp_min, exp_max = robust_y_domain(exp_series)
    assert exp_min < exp_max < math.exp(20) * 0.5

    quad_series = sample_function("a * x ** 2 - 1", "a", [1, 2], -2, 2)
    quad_min, quad_max = robust_y_domain(quad_series)
    assert quad_min < -1.0
    assert quad_max > 7.0

    [sin_points] = sample_function("sin(x)", "a", [1], -5, 5)
    assert all(point.y is not None for point in sin_points)
    sin_min, sin_max = robust_y_domain([sin_points])
    assert sin_min < -1.0
    assert sin_max > 1.0


def test_sample_function_allows_partial_domain_above_half_and_rejects_under_half():
    [partial] = sample_function("sqrt(x)", "a", [1], -1, 4)
    assert len(partial) == 201
    assert all(point.y is None for point in partial if point.x < 0)
    assert all(point.y is not None for point in partial if point.x >= 0)

    with pytest.raises(ValueError):
        sample_function("sqrt(x)", "a", [1], -10, 1)

    with pytest.raises(ValueError):
        sample_function("log(-x)", "a", [1], 1, 2)


def test_robust_y_domain_handles_constant_function_and_empty_finite_values():
    const_series = sample_function("0 * x + 5", "a", [1], -2, 2)
    y_min, y_max = robust_y_domain(const_series)
    assert y_min < 5.0 < y_max

    with pytest.raises(ValueError):
        robust_y_domain([[PlotPoint(x=0.0, y=None)]])


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "x.real",
        "x ** 101",
        "sqrt(x) + x ** 101",
        "-" * 30 + "x",
    ],
)
def test_sample_function_still_rejects_disallowed_ast_depth_and_exponent(expression):
    with pytest.raises(ValueError):
        sample_function(expression, "a", [1], -1, 4)


def test_sample_function_still_rejects_invalid_range_and_parameter():
    with pytest.raises(ValueError):
        sample_function("x", "x", [1], 0, 1)
    with pytest.raises(ValueError):
        sample_function("x", "a", [1], 2, 1)
