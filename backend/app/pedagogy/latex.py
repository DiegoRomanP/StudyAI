from __future__ import annotations

import re

_CONTROL_COMMANDS: dict[str, tuple[str, frozenset[str]]] = {
    "\f": (
        "f",
        frozenset({"frac", "forall", "flat", "frown", "fbox"}),
    ),
    "\t": (
        "t",
        frozenset({
            "times", "text", "textbf", "textit", "textrm", "textsf", "texttt",
            "textcolor", "textstyle", "theta", "tau", "to", "tan", "tanh", "top",
            "triangle", "triangleleft", "triangleright", "triangleq", "tilde",
            "therefore", "tfrac", "tiny",
        }),
    ),
    "\n": (
        "n",
        frozenset({
            "neq", "ne", "nabla", "nu", "natural", "neg", "ni", "notin", "not",
            "nleq", "ngeq", "nless", "ngtr", "nmid", "nparallel", "nprec", "nsucc",
            "nsubseteq", "nsupseteq", "ntriangleleft", "ntriangleright", "nvdash",
            "normalsize", "nolimits", "newline", "nwarrow", "nearrow",
        }),
    ),
    "\b": (
        "b",
        frozenset({
            "beta", "binom", "bar", "begin", "big", "bigg", "bigcap", "bigcup",
            "bigodot", "bigoplus", "bigotimes", "bigsqcup", "biguplus", "bigvee",
            "bigwedge", "bigcirc", "bullet", "bmod", "bot", "bowtie", "boxdot",
            "boxminus", "boxplus", "boxtimes", "boldsymbol", "boxed", "bmatrix",
            "brace", "brack", "breve", "because", "between", "bm",
        }),
    ),
    "\r": (
        "r",
        frozenset({
            "right", "rightarrow", "rho", "rangle", "rbrack", "rceil", "rfloor",
            "rbrace", "rm", "rmfamily", "rtimes", "rhd", "risingdotseq",
        }),
    ),
}

_CONTROL_ESCAPE_RE = re.compile(r"([\f\t\n\b\r])([A-Za-z]+)")
_OUTER_DELIMITERS = (
    ("$$", "$$", True),
    ("$", "$", False),
    (r"\[", r"\]", True),
    (r"\(", r"\)", False),
)


def _replace_control_escape(match: re.Match[str]) -> str:
    ctrl, tail = match.groups()
    leading, commands = _CONTROL_COMMANDS[ctrl]
    candidate = leading + tail
    if candidate in commands:
        return "\\" + candidate
    return match.group(0)


def restore_latex_escapes(value: str) -> str:
    return _CONTROL_ESCAPE_RE.sub(_replace_control_escape, value)


def _find_closing_fence(text: str, pos: int, marker_char: str, min_len: int) -> int:
    n = len(text)
    while pos < n:
        line_end = text.find("\n", pos)
        if line_end == -1:
            line_end = n
        line = text[pos:line_end]
        stripped = line.lstrip(" ")
        if (
            len(line) - len(stripped) <= 3
            and stripped.startswith(marker_char * min_len)
            and not stripped.lstrip(marker_char).strip()
        ):
            return line_end + 1 if line_end < n else n
        pos = line_end + 1
    return n


def _find_closing_backticks(text: str, pos: int, count: int) -> int:
    n = len(text)
    i = pos
    while i < n:
        if text[i] == "`":
            j = i
            while j < n and text[j] == "`":
                j += 1
            if j - i == count:
                return j
            i = j
        else:
            i += 1
    return -1


def _find_closing_math(
    text: str, pos: int, closer: str, allow_blank_lines: bool
) -> int:
    n = len(text)
    i = pos
    while i < n:
        ch = text[i]
        if ch == "\\":
            if text.startswith(closer, i):
                return i
            i += 2
            continue
        if not allow_blank_lines and ch == "\n" and i + 1 < n and text[i + 1] == "\n":
            return -1
        if text.startswith(closer, i):
            if closer == "$" and i + 1 < n and text[i + 1] == "$":
                return -1
            return i
        i += 1
    return -1


def restore_latex_escapes_in_markdown(value: str) -> str:
    out: list[str] = []
    n = len(value)
    i = 0
    while i < n:
        if i == 0 or value[i - 1] == "\n":
            line_end = value.find("\n", i)
            if line_end == -1:
                line_end = n
            line = value[i:line_end]
            stripped = line.lstrip(" ")
            if len(line) - len(stripped) <= 3 and (
                stripped.startswith("```") or stripped.startswith("~~~")
            ):
                marker = stripped[0]
                count = len(stripped) - len(stripped.lstrip(marker))
                if marker == "~" or "`" not in stripped[count:]:
                    next_pos = line_end + 1 if line_end < n else n
                    end = _find_closing_fence(value, next_pos, marker, count)
                    out.append(value[i:end])
                    i = end
                    continue

        ch = value[i]
        if ch == "`":
            j = i
            while j < n and value[j] == "`":
                j += 1
            end = _find_closing_backticks(value, j, j - i)
            if end != -1:
                out.append(value[i:end])
                i = end
                continue
            out.append(value[i:j])
            i = j
            continue

        if ch == "\\":
            end = min(i + 2, n)
            out.append(value[i:end])
            i = end
            continue

        if ch == "$":
            is_display = i + 1 < n and value[i + 1] == "$"
            delim = "$$" if is_display else "$"
            start = i + len(delim)
            close = _find_closing_math(value, start, delim, allow_blank_lines=is_display)
            if close != -1:
                out.append(delim)
                out.append(restore_latex_escapes(value[start:close]))
                out.append(delim)
                i = close + len(delim)
                continue
            out.append(delim)
            i = start
            continue

        out.append(ch)
        i += 1
    return "".join(out)


def _strip_outer_delimiters(text: str) -> str:
    current = text.strip()
    while current:
        stripped = False
        for opener, closer, allow_blank in _OUTER_DELIMITERS:
            if opener == "$" and current.startswith("$$"):
                continue
            if current.startswith(opener):
                close = _find_closing_math(current, len(opener), closer, allow_blank)
                if close != -1 and close + len(closer) == len(current):
                    current = current[len(opener) : close].strip()
                    stripped = True
                    break
        if not stripped:
            break
    return current


def normalize_latex(value: str) -> str:
    text = _strip_outer_delimiters(value)
    if not text:
        return ""

    segments: list[tuple[bool, str]] = []
    prose: list[str] = []
    has_math = False
    n = len(text)
    i = 0

    while i < n:
        matched_math = False
        for opener, closer, allow_blank in _OUTER_DELIMITERS:
            if opener == "$" and text.startswith("$$", i):
                continue
            if text.startswith(opener, i):
                close = _find_closing_math(
                    text, i + len(opener), closer, allow_blank_lines=allow_blank
                )
                if close != -1:
                    if prose:
                        segments.append((False, "".join(prose)))
                        prose.clear()
                    segments.append((True, text[i + len(opener) : close].strip()))
                    has_math = True
                    i = close + len(closer)
                    matched_math = True
                    break
        if matched_math:
            continue

        if text[i] == "\\":
            end = min(i + 2, n)
            prose.append(text[i:end])
            i = end
            continue

        prose.append(text[i])
        i += 1

    if not has_math:
        return text

    if prose:
        segments.append((False, "".join(prose)))

    parts: list[str] = []
    for is_math, segment in segments:
        if is_math:
            if segment:
                parts.append(segment)
        elif segment.strip():
            parts.append(f"\\text{{{segment}}}")
    return " ".join(parts)
