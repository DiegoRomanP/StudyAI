"""Accessible lesson stimuli with server-validated source evidence."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Annotated, Literal, get_args

from pydantic import (
    AfterValidator,
    BeforeValidator,
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    StringConstraints,
    TypeAdapter,
    field_validator,
    model_validator,
)

from app.pedagogy.latex import (
    normalize_latex,
    restore_latex_escapes,
    restore_latex_escapes_in_markdown,
)
from app.pedagogy.svg_sanitizer import sanitize_svg

_UNSAFE_TEXT = re.compile(
    r"<\s*/?\s*[a-z][^>]*>|\]\s*\(|(?:https?|ftp)://|www\.|javascript:\S|data:(?:[a-z0-9.+-]+/|[;,])",
    re.I,
)
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*?)(?:[ \t]+#+)?[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_NUMBER = re.compile(r"(?<![\w.,])[-+]?[0-9]+(?:[.,][0-9]+)?(?!\w|[.,][0-9])")
_MEASUREMENTS = re.compile(r";|(?<=[.!?])\s+")


def _safe_text(value: str) -> str:
    if _UNSAFE_TEXT.search(unicodedata.normalize("NFKC", value)):
        raise ValueError("El estímulo debe usar texto y datos sin enlaces ni HTML.")
    return value


def _restore_markdown_latex(value: object) -> object:
    return restore_latex_escapes_in_markdown(value) if isinstance(value, str) else value


def _restore_latex(value: object) -> object:
    return restore_latex_escapes(value) if isinstance(value, str) else value


Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160), AfterValidator(_safe_text)
]
Body = Annotated[
    str,
    BeforeValidator(_restore_markdown_latex),
    StringConstraints(strip_whitespace=True, min_length=1, max_length=4000),
    AfterValidator(_safe_text),
]
EquivalentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24000), AfterValidator(_safe_text)
]
ShortLabel = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60), AfterValidator(_safe_text)
]
Identifier = Annotated[
    str, StringConstraints(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
]
Number = Annotated[FiniteFloat, Field(strict=True)]
GraphValue = Label | Number


class _StimulusModel(BaseModel):
    model_config = ConfigDict(extra="forbid", revalidate_instances="always")


class _StimulusBase(_StimulusModel):
    id: Identifier
    title: Label
    objective_ids: list[Identifier] = Field(min_length=1, max_length=12)
    origin: Literal["derived", "generated_example"]
    source_id: Identifier | None = None

    @model_validator(mode="after")
    def validate_provenance(self) -> _StimulusBase:
        if (self.origin == "derived") != (self.source_id is not None):
            raise ValueError("Solo los estímulos derivados requieren una referencia de material.")
        if len(set(self.objective_ids)) != len(self.objective_ids):
            raise ValueError("Los objetivos del estímulo deben ser únicos.")
        return self


class DiagramNode(_StimulusModel):
    id: Identifier
    label: Label


class DiagramEdge(_StimulusModel):
    from_id: Identifier
    to_id: Identifier
    label: Label


def _check_links(nodes: Sequence[DiagramNode], edges: Sequence[DiagramEdge]) -> set[str]:
    ids = {node.id for node in nodes}
    links = {(edge.from_id, edge.to_id, edge.label) for edge in edges}
    if len(ids) != len(nodes) or len(links) != len(edges):
        raise ValueError("Los nodos y relaciones del diagrama deben ser únicos.")
    if any(start not in ids or end not in ids for start, end, _ in links):
        raise ValueError("Cada relación debe referirse a nodos del diagrama.")
    return ids


class DiagramStimulus(_StimulusBase):
    kind: Literal["diagram"]
    origin: Literal["derived"]
    nodes: list[DiagramNode] = Field(min_length=2, max_length=12)
    edges: list[DiagramEdge] = Field(min_length=1, max_length=18)
    text_alternative: EquivalentText

    @model_validator(mode="after")
    def validate_links(self) -> DiagramStimulus:
        _check_links(self.nodes, self.edges)
        return self


class GraphPoint(_StimulusModel):
    x: GraphValue
    y: Number


class GraphSeries(_StimulusModel):
    name: Label
    points: list[GraphPoint] = Field(min_length=1, max_length=30)


class GraphStimulus(_StimulusBase):
    kind: Literal["graph"]
    origin: Literal["derived"]
    x_label: Label
    y_label: Label
    x_unit: Label | None = None
    y_unit: Label | None = None
    series: list[GraphSeries] = Field(min_length=1, max_length=4)
    text_alternative: EquivalentText

    @model_validator(mode="after")
    def unique_series(self) -> GraphStimulus:
        if len({series.name.casefold() for series in self.series}) != len(self.series):
            raise ValueError("Los nombres de las series deben ser únicos.")
        return self


class CaseStimulus(_StimulusBase):
    kind: Literal["case"]
    body_markdown: Body


class LongTextStimulus(_StimulusBase):
    kind: Literal["long_text"]
    origin: Literal["derived"]
    body_markdown: Body


class SvgStimulus(_StimulusBase):
    """An illustrative drawing written by the AI; stored already sanitized."""

    kind: Literal["svg"]
    origin: Literal["generated_example"]
    svg: Annotated[str, BeforeValidator(sanitize_svg)]
    text_alternative: EquivalentText


FIGURE_MARKER = re.compile(r"\[figura:(\d+)\]")


class FigureStimulus(_StimulusBase):
    """A figure extracted from the learner's own document, shown by its server-side ID."""

    kind: Literal["figure"]
    origin: Literal["derived"]
    asset_id: Annotated[int, Field(gt=0)]
    text_alternative: EquivalentText


class VisualStep(_StimulusModel):
    focus: Identifier
    caption: Label


class VisualStimulus(_StimulusBase):
    origin: Literal["generated_example"]
    purpose: Label
    steps: list[VisualStep] = Field(min_length=2, max_length=6)
    text_alternative: EquivalentText

    def _require_focus(self, ids: set[str]) -> None:
        if any(step.focus not in ids for step in self.steps):
            raise ValueError("Cada paso debe señalar un elemento del visual.")


ExplainerLayout = Literal["process", "cycle", "parts", "compare", "timeline", "hierarchy"]
ExplainerIcon = Literal[
    "activity", "atom", "book-open", "brain", "calculator", "calendar", "check", "circle-alert", "clock",
    "cloud", "cog", "cpu", "database", "dna", "droplet", "factory", "file-text", "flag", "flame",
    "flask-conical", "globe", "heart-pulse", "landmark", "leaf", "lightbulb", "link", "map-pin",
    "microscope", "refresh-cw", "scale", "search", "shield", "sun", "target", "users", "zap",
]
EXPLAINER_ICONS: tuple[str, ...] = get_args(ExplainerIcon)


class ExplainerNode(DiagramNode):
    label: ShortLabel
    icon: ExplainerIcon | None = None


class ExplainerEdge(DiagramEdge):
    label: ShortLabel


class ExplainerStimulus(VisualStimulus):
    kind: Literal["explainer"]
    layout: ExplainerLayout
    nodes: list[ExplainerNode] = Field(min_length=2, max_length=8)
    edges: list[ExplainerEdge] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def validate_elements(self) -> ExplainerStimulus:
        self._require_focus(_check_links(self.nodes, self.edges))
        return self


class EquationLine(_StimulusModel):
    id: Identifier
    latex: Annotated[
        str,
        BeforeValidator(_restore_latex),
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
    explanation: Label

    @field_validator("latex")
    @classmethod
    def safe_latex(cls, value: str) -> str:
        from app.pedagogy.function_plot import check_latex

        return check_latex(normalize_latex(value))


class EquationStepsStimulus(VisualStimulus):
    kind: Literal["equation_steps"]
    lines: list[EquationLine] = Field(min_length=2, max_length=6)

    @model_validator(mode="after")
    def validate_elements(self) -> EquationStepsStimulus:
        ids = {line.id for line in self.lines}
        if len(ids) != len(self.lines):
            raise ValueError("Las líneas de la derivación deben ser únicas.")
        self._require_focus(ids)
        return self


class PlotPoint(_StimulusModel):
    x: Number
    y: Number | None


class FunctionPlotStimulus(VisualStimulus):
    kind: Literal["function_plot"]
    expression: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80), AfterValidator(_safe_text)
    ]
    parameter: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,15}$")]
    values: list[Number] = Field(min_length=2, max_length=6)
    x_min: Number
    x_max: Number
    y_min: Number | None = None
    y_max: Number | None = None
    x_label: Label
    y_label: Label
    series: list[Annotated[list[PlotPoint], Field(min_length=1, max_length=201)]] = Field(
        default_factory=list, max_length=6
    )

    @model_validator(mode="after")
    def validate_elements(self) -> FunctionPlotStimulus:
        if self.parameter == "x" or len(set(self.values)) != len(self.values):
            raise ValueError("El parámetro debe ser distinto de x y sus valores, únicos.")
        if not 0 < self.x_max - self.x_min <= 1000:
            raise ValueError("El rango de x debe ser creciente y de ancho máximo 1000.")
        if (self.y_min is None) != (self.y_max is None) or (
            self.y_min is not None and self.y_max is not None and self.y_min >= self.y_max
        ):
            raise ValueError("El rango de y debe ser creciente cuando se especifica.")
        if self.series and len(self.series) != len(self.values):
            raise ValueError("Debe haber una serie por cada valor del parámetro.")
        self._require_focus({str(index) for index in range(len(self.values))})
        return self


Stimulus = Annotated[
    DiagramStimulus
    | GraphStimulus
    | CaseStimulus
    | LongTextStimulus
    | SvgStimulus
    | FigureStimulus
    | ExplainerStimulus
    | EquationStepsStimulus
    | FunctionPlotStimulus,
    Field(discriminator="kind"),
]
_STIMULUS = TypeAdapter(Stimulus)


_BULLETS = "•●▪◦‣∙"
# Models retype quotes: a PDF bullet or a typographic quote mark must not void a citation.
# The match still returns the server's own text, so nothing unverified is published.
_QUOTE_VARIANTS = {char: "['‘’]" for char in "'‘’"} | {char: "[\"“”«»]" for char in "\"“”«»"}
_GAP = rf"[\s{_BULLETS}]+"


def _token_pattern(token: str) -> str:
    return "".join(_QUOTE_VARIANTS.get(char) or re.escape(char) for char in token)


def _literal_match(source: str, quote: str) -> re.Match[str] | None:
    tokens = [token for token in unicodedata.normalize("NFKC", quote).split() if token.strip(_BULLETS)]
    if not tokens:
        return None
    start = r"(?<!\w)" if tokens[0][0].isalnum() else ""
    end = r"(?!\w)" if tokens[-1][-1].isalnum() else ""
    if tokens[0][0].isdigit():
        start += r"(?<!\d[.,/])(?<![+\-−])"
    if tokens[-1][-1].isdigit():
        end += r"(?![.,/]\d)"
    pattern = start + _GAP.join(map(_token_pattern, tokens)) + end
    return re.search(pattern, unicodedata.normalize("NFKC", source))


def evidence_excerpt(sources: Mapping[str, str], source_id: str, quote: str) -> str:
    """Return the server's matching excerpt, preserving its line boundaries."""
    source = sources.get(source_id)
    if source is not None and isinstance(quote, str) and 0 < len(quote) <= 4000:
        match = _literal_match(source, quote)
        if match is not None:
            return match.group()
    raise ValueError("El fragmento no está en el contexto de la sesión.")


def has_source_heading(source: str, heading: str) -> bool:
    """Check Markdown heading text outside fenced code."""
    fence = ""
    for line in source.splitlines():
        marker = _FENCE.fullmatch(line)
        if marker:
            token, remainder = marker.groups()
            if not fence:
                fence = token
            elif token.startswith(fence) and not remainder.strip():
                fence = ""
        elif not fence:
            candidate = _HEADING.fullmatch(line)
            if candidate is not None and candidate.group(1) == heading:
                return True
    return False


def _words(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _label_pattern(value: str) -> str:
    label = _words(value)
    start = r"(?<!\w)" if label[0].isalnum() else ""
    end = r"(?!\w)" if label[-1].isalnum() else ""
    return start + re.escape(label) + end


def _diagram_equivalent(stimulus: DiagramStimulus, excerpt: str) -> str:
    labels = {node.id: _label_pattern(node.label) for node in stimulus.nodes}
    rows = [_words(line) for line in excerpt.splitlines()]
    if any(not any(re.search(label, row) for row in rows) for label in labels.values()):
        raise ValueError("El contexto debe contener cada nodo del diagrama.")
    for edge in stimulus.edges:
        gap = r"\s+(?:(?:el|la|los|las|un|una|unos|unas)\s+)?"
        relation = gap.join((labels[edge.from_id], _label_pattern(edge.label), labels[edge.to_id]))
        if not any(re.search(relation, row) for row in rows):
            raise ValueError("La relación del diagrama debe aparecer en el fragmento.")
    names = {node.id: node.label for node in stimulus.nodes}
    connected = {id_ for edge in stimulus.edges for id_ in (edge.from_id, edge.to_id)}
    lines = [f"{names[edge.from_id]} {edge.label} {names[edge.to_id]}" for edge in stimulus.edges]
    lines.extend(f"Nodo sin conexión: {label}" for id_, label in names.items() if id_ not in connected)
    return "\n".join(lines)


def _value_spans(row: str, value: str | float) -> list[tuple[int, int]]:
    if isinstance(value, str):
        return [match.span() for match in re.finditer(_label_pattern(value), row)]
    expected = Decimal(str(value))
    return [
        match.span()
        for match in _NUMBER.finditer(row)
        if Decimal(match.group().replace(",", ".")) == expected
    ]


def _graph_equivalent(stimulus: GraphStimulus, excerpt: str) -> str:
    context = _words(excerpt)
    axes = (stimulus.x_label, stimulus.y_label, stimulus.x_unit, stimulus.y_unit)
    if any(label and not re.search(_label_pattern(label), context) for label in axes):
        raise ValueError("Los ejes y unidades deben aparecer en el fragmento.")
    rows = [_words(segment) for line in excerpt.splitlines() for segment in _MEASUREMENTS.split(line)]
    for series in stimulus.series:
        series_rows = rows if len(stimulus.series) == 1 else [
            row for row in rows if re.search(_label_pattern(series.name), row)
        ]
        for point in series.points:
            if not any(
                x_end <= y_start and _NUMBER.search(row, x_end, y_start) is None
                for row in series_rows
                for _, x_end in _value_spans(row, point.x)
                for y_start, _ in _value_spans(row, point.y)
            ):
                raise ValueError("El par de valores debe aparecer junto en el fragmento.")

    x_heading = f"{stimulus.x_label} ({stimulus.x_unit})" if stimulus.x_unit else stimulus.x_label
    y_heading = f"{stimulus.y_label} ({stimulus.y_unit})" if stimulus.y_unit else stimulus.y_label
    return "\n".join([
        f"{x_heading} → {y_heading}",
        *(f"{series.name}: {point.x} → {point.y}" for series in stimulus.series for point in series.points),
    ])


def validate_stimuli(
    raw: Sequence[dict[str, object]], sources: Mapping[str, str], objective_ids: set[str]
) -> list[Stimulus]:
    if len(raw) > 12:
        raise ValueError("La sesión admite hasta 12 estímulos.")
    result: list[Stimulus] = []
    stimulus_ids: set[str] = set()
    for data in raw:
        if not isinstance(data, Mapping):
            raise ValueError("Cada estímulo debe ser un objeto.")
        public_data = dict(data)
        quote = public_data.pop("evidence_quote", None)
        stimulus = _STIMULUS.validate_python(public_data)
        if stimulus.id in stimulus_ids or not set(stimulus.objective_ids).issubset(objective_ids):
            raise ValueError("El estímulo necesita un ID único y objetivos de la sesión.")

        if stimulus.source_id is None:
            if quote is not None:
                raise ValueError("Un ejemplo generado no puede declarar evidencia de fuente.")
        else:
            if not isinstance(quote, str):
                raise ValueError("El estímulo derivado requiere una cita del fragmento.")
            excerpt = evidence_excerpt(sources, stimulus.source_id, quote)
            if isinstance(stimulus, FigureStimulus):
                # Only a figure retrieved for this session (and so from the plan's own documents).
                markers = {int(match) for match in FIGURE_MARKER.findall(sources[stimulus.source_id])}
                if stimulus.asset_id not in markers:
                    raise ValueError("La figura debe aparecer en el fragmento citado.")
            elif isinstance(stimulus, DiagramStimulus):
                stimulus = stimulus.model_copy(update={"text_alternative": _diagram_equivalent(stimulus, excerpt)})
            elif isinstance(stimulus, GraphStimulus):
                stimulus = stimulus.model_copy(update={"text_alternative": _graph_equivalent(stimulus, excerpt)})
            elif _literal_match(excerpt, stimulus.body_markdown) is None:
                raise ValueError("El texto mostrado debe estar en el fragmento.")

        stimulus_ids.add(stimulus.id)
        result.append(stimulus)
    return result
