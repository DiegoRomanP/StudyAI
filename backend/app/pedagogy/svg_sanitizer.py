"""Rebuild an LLM-written SVG from an allowlist, so only drawing and safe animation survive.

Everything not listed (scripts, event handlers, links, external references,
embedded HTML, CSS) is dropped rather than rejected: a diagram with one bad
attribute still renders. Only text that is not a well-formed SVG fails.
The browser shows the result inside ``<img>``, which never runs scripts either.
``check_lesson_visual`` adds the stricter criteria for newly generated visuals.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Sequence

_SVG_NS = "http://www.w3.org/2000/svg"
MAX_SVG_CHARS = 20_000

_DRAWN = frozenset({"path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text"})
_ELEMENTS = _DRAWN | {
    "svg", "g", "tspan", "defs", "marker", "title", "desc", "linearGradient", "radialGradient", "stop",
}
_ATTRIBUTES = frozenset({
    "id", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height",
    "d", "points", "transform", "viewBox", "preserveAspectRatio",
    "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray",
    "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "opacity", "font-size", "font-family",
    "font-weight", "font-style", "text-anchor", "dominant-baseline", "dx", "dy",
    "markerWidth", "markerHeight", "refX", "refY", "orient", "markerUnits",
    "offset", "stop-color", "stop-opacity", "gradientUnits", "fx", "fy",
    "marker-start", "marker-mid", "marker-end", "role", "aria-label",
})
_ANIMATIONS = frozenset({"animate", "animateTransform", "animateMotion"})
_ANIMATION_ATTRIBUTES = frozenset({
    "attributeName", "type", "from", "to", "by", "values", "begin", "dur", "repeatCount", "fill",
    "path", "rotate", "keyTimes", "keyPoints", "keySplines", "calcMode", "additive", "accumulate",
})
_ANIMATABLE = frozenset({
    "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height", "d", "points",
    "transform", "opacity", "fill", "fill-opacity", "stroke", "stroke-opacity", "stroke-width",
    "stroke-dasharray", "stroke-dashoffset", "offset", "stop-color", "stop-opacity",
})
_CLOCK = re.compile(r"^\s*(\d{1,4}(?:\.\d{1,3})?)(ms|s)?\s*$")
_COUNT = re.compile(r"^\s*\d{1,4}(?:\.\d{1,3})?\s*$")
# Paints and marker references may only point inside the same SVG: url(#id).
_URL = re.compile(r"url\(\s*([^)]*)\)", re.I)
_LOCAL_URL = re.compile(r"^#[A-Za-z][\w.-]*$")

_STATIC_LIMITS = (8_000, 40)
_ANIMATED_LIMITS = (12_000, 60)
_MAX_TEXTS = 12
_MAX_SECONDS = 8.0
_MAX_REPEATS = 3.0
_MIN_FONT = 12.0
_VIEW_WIDTH = 400.0
_VIEW_HEIGHTS = (200.0, 300.0)
_BACKGROUND = "#ffffff"
_TEXT_INKS = ("#101a30", "#1d2b44", "#30415e", "#1e3a8a", "#14532d", "#7f1d1d")


def sanitize_svg(markup: str) -> str:
    """Return a safe SVG string, or raise ``ValueError`` if it is not a usable SVG."""
    return _serialize(_clean_root(markup))


def check_lesson_visual(markup: str, step_ids: Sequence[str]) -> str:
    root = _clean_root(markup)
    height = _view_height(root)
    background = {"x": "0", "y": "0", "width": "400", "height": f"{height:g}", "fill": _BACKGROUND}
    if len(root) and root[0].tag == "rect" and root[0].attrib == background:
        root.remove(root[0])
    elements = list(root.iter())
    animations = [element for element in elements if element.tag in _ANIMATIONS]
    if animations and not step_ids:
        raise ValueError("Un visual animado necesita pasos.")
    max_chars, max_drawn = _ANIMATED_LIMITS if step_ids else _STATIC_LIMITS
    if len(_serialize(root)) > max_chars:
        raise ValueError("El visual supera el tamaño permitido.")
    if sum(element.tag in _DRAWN for element in elements) > max_drawn:
        raise ValueError("El visual tiene demasiados elementos.")
    if sum(element.tag == "text" for element in elements) > _MAX_TEXTS:
        raise ValueError("El visual tiene demasiados textos.")
    for animation in animations:
        _check_timing(animation)
    if step_ids:
        _check_steps(elements, step_ids)
    for element in elements:
        if element.tag in ("text", "tspan"):
            _apply_text_style(element)
    root.insert(0, ET.Element("rect", background))
    return _serialize(root)


def _clean_root(markup: str) -> ET.Element:
    if not isinstance(markup, str) or len(markup) > MAX_SVG_CHARS:
        raise ValueError("El SVG debe ser texto de hasta 20000 caracteres.")
    # The XML parser would expand entities; a diagram never needs them.
    if re.search(r"<!(DOCTYPE|ENTITY)", markup, re.I):
        raise ValueError("El SVG no puede declarar DOCTYPE ni entidades.")
    try:
        root = ET.fromstring(markup.strip())
    except ET.ParseError as exc:
        raise ValueError("El SVG no es XML válido.") from exc
    if _local(root.tag) != "svg":
        raise ValueError("El elemento raíz debe ser <svg>.")
    clean = _copy(root)
    if "viewBox" not in clean.attrib and {"width", "height"} <= clean.attrib.keys():
        clean.set("viewBox", f"0 0 {clean.get('width')} {clean.get('height')}")
    return clean


def _serialize(root: ET.Element) -> str:
    root.attrib.pop("xmlns", None)
    root.set("xmlns", _SVG_NS)  # last, so a second pass yields the same string
    output = ET.tostring(root, encoding="unicode")
    # Serializing can lengthen the markup; checking the output keeps stored SVGs revalidatable.
    if len(output) > MAX_SVG_CHARS:
        raise ValueError("El SVG debe ser texto de hasta 20000 caracteres.")
    return output


def _local(tag: object) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _copy(element: ET.Element) -> ET.Element:
    tag = _local(element.tag)
    clean = ET.Element(tag)
    allowed = _ANIMATION_ATTRIBUTES if tag in _ANIMATIONS else _ATTRIBUTES
    for name, value in element.attrib.items():
        name = _local(name)
        if name in allowed and _safe_value(value) and (tag not in _ANIMATIONS or _safe_timing(name, value)):
            clean.set(name, value)
    clean.text = element.text
    for child in element:
        child_tag = _local(child.tag)
        copied = _copy(child) if child_tag in _ELEMENTS or child_tag in _ANIMATIONS else None
        if copied is not None and (
            child_tag not in ("animate", "animateTransform") or "attributeName" in copied.attrib
        ):
            copied.tail = child.tail
            clean.append(copied)
        elif child.tail:  # drop the element, keep the text after it
            if len(clean):
                clean[-1].tail = (clean[-1].tail or "") + child.tail
            else:
                clean.text = (clean.text or "") + child.tail
    return clean


def _safe_value(value: str) -> bool:
    if "\\" in value or "javascript:" in value.lower() or "expression(" in value.lower():
        return False
    return all(_LOCAL_URL.match(target.strip(" '\"")) for target in _URL.findall(value))


def _safe_timing(name: str, value: str) -> bool:
    if name == "attributeName":
        return value in _ANIMATABLE
    if name in ("begin", "dur"):
        return _CLOCK.match(value) is not None
    if name == "repeatCount":
        return _COUNT.match(value) is not None
    return True


def _seconds(value: str) -> float:
    number, unit = _CLOCK.match(value).groups()
    return float(number) / (1000 if unit == "ms" else 1)


def _check_timing(animation: ET.Element) -> None:
    duration = animation.get("dur")
    if duration is None or not 0 < _seconds(duration) <= _MAX_SECONDS:
        raise ValueError("Cada animación dura entre 0 y 8 segundos.")
    if float(animation.get("repeatCount", "1")) > _MAX_REPEATS:
        raise ValueError("Una animación se repite 3 veces como máximo.")


def _check_steps(elements: list[ET.Element], step_ids: Sequence[str]) -> None:
    groups = [element for element in elements if element.tag == "g" and element.get("id") in step_ids]
    found = sorted(group.get("id") for group in groups)
    if not 2 <= len(step_ids) <= 5 or len(set(step_ids)) != len(step_ids) or found != sorted(step_ids):
        raise ValueError("Cada paso necesita su propio grupo <g id> en el dibujo.")
    if any(inner is not group and inner in groups for group in groups for inner in group.iter()):
        raise ValueError("Los grupos de los pasos no pueden anidarse.")


def _view_height(root: ET.Element) -> float:
    try:
        x, y, width, height = (float(part) for part in re.split(r"[\s,]+", root.get("viewBox", "").strip()))
    except ValueError as exc:
        raise ValueError("El visual necesita un viewBox de 400 de ancho.") from exc
    low, high = _VIEW_HEIGHTS
    if (x, y, width) != (0, 0, _VIEW_WIDTH) or not low <= height <= high:
        raise ValueError("El viewBox debe ser 400 de ancho y entre 200 y 300 de alto.")
    return height


def _apply_text_style(element: ET.Element) -> None:
    if element.get("fill", "").lower() not in _TEXT_INKS:
        element.set("fill", _TEXT_INKS[0])
    size = element.get("font-size")
    if size is not None:
        number = re.fullmatch(r"\s*(\d+(?:\.\d+)?)(?:px)?\s*", size)
        if number is None or float(number.group(1)) < _MIN_FONT:
            element.set("font-size", f"{_MIN_FONT:g}")
