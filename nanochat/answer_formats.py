"""
Reference parser for the answer formats in docs/answer-formats.md (no torch needed).

Used to check training rows and to score what a model writes. Parsing is strict on purpose:
the chat UI may repair a sloppy block, but training data and scores should not hide one.
"""

import re

CHART_TYPES = ("bar", "line", "pie")
MAX_SERIES, MIN_ROWS, MAX_ROWS = 4, 2, 24
MIN_FACTS, MAX_FACTS = 2, 8

WIDGETS = {  # type: {field: (lowest, highest)}. Keep in sync with services/frontend/lib/widget.ts
    "projectile": {"speed": (1, 100), "angle": (5, 90), "gravity": (1, 25)},
    "toss": {"train_speed": (0, 60), "throw_speed": (1, 15)},
    "line": {"a": (-10, 10), "b": (-20, 20)},
    "quadratic": {"a": (-5, 5), "b": (-10, 10), "c": (-20, 20)},
    "interest": {"amount": (100, 1_000_000), "rate": (0, 30), "years": (1, 50)},
}

FENCE_RE = re.compile(r"^( *)```([\w+#-]*)[ \t]*\n(.*?)^\1```[ \t]*$", re.DOTALL | re.MULTILINE)
NUMBER_RE = re.compile(r"-?\d+(\.\d+)?")
TABLE_RULE_RE = re.compile(r"^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?$")


class FormatError(ValueError):
    pass


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def parse_chart(body: str) -> dict:
    lines = [line for line in body.splitlines() if line.strip()]
    head = {}
    while lines and "|" not in lines[0]:
        key, colon, value = lines.pop(0).partition(":")
        key = key.strip()
        if not colon or key not in ("type", "title", "unit") or key in head or not value.strip():
            raise FormatError(f"bad chart header line: {key!r}")
        head[key] = value.strip()
    if head.get("type") not in CHART_TYPES:
        raise FormatError("chart type must be bar, line or pie")
    if "title" not in head:
        raise FormatError("chart has no title")
    rows = [_cells(line) for line in lines]
    if not MIN_ROWS + 1 <= len(rows) <= MAX_ROWS + 1:
        raise FormatError("chart needs a column row and 2 to 24 data rows")
    columns, rows = rows[0], rows[1:]
    if not 2 <= len(columns) <= MAX_SERIES + 1:
        raise FormatError("chart needs 1 to 4 series")
    if head["type"] == "pie" and len(columns) != 2:
        raise FormatError("a pie has exactly one series")
    data = []
    for row in rows:
        if len(row) != len(columns) or not all(row):
            raise FormatError(f"chart row does not match the columns: {row}")
        if not all(NUMBER_RE.fullmatch(cell) for cell in row[1:]):
            raise FormatError(f"chart value is not a plain number: {row}")
        values = [float(cell) for cell in row[1:]]
        if head["type"] == "pie" and values[0] < 0:
            raise FormatError("pie value is negative")
        data.append((row[0], values))
    return {**head, "columns": columns, "rows": data}


def parse_card(body: str) -> dict:
    facts = []
    for line in body.splitlines():
        if not line.strip():
            continue
        label, colon, value = line.partition(":")
        if not colon or not label.strip() or not value.strip():
            raise FormatError(f"card line is not 'Label: value': {line!r}")
        facts.append((label.strip(), value.strip()))
    if not facts or facts[0][0] != "title":
        raise FormatError("card must start with a title")
    title, facts = facts[0][1], facts[1:]
    if not MIN_FACTS <= len(facts) <= MAX_FACTS:
        raise FormatError("card needs 2 to 8 facts")
    return {"title": title, "facts": facts}


def parse_widget(body: str) -> dict:
    given = {}
    for line in body.splitlines():
        if not line.strip():
            continue
        key, colon, value = (part.strip() for part in line.partition(":"))
        if not colon or not value or key in given:
            raise FormatError(f"widget line is not 'field: value': {line!r}")
        given[key] = value
    kind, title = given.pop("type", None), given.pop("title", None)
    if kind not in WIDGETS:
        raise FormatError(f"unknown widget type: {kind}")
    values = {}
    for key, value in given.items():
        if key not in WIDGETS[kind]:
            raise FormatError(f"{kind} has no field {key!r}")
        low, high = WIDGETS[kind][key]
        if not NUMBER_RE.fullmatch(value) or not low <= float(value) <= high:
            raise FormatError(f"{key} is not a number from {low} to {high}: {value!r}")
        values[key] = float(value)
    return {"type": kind, "title": title, "values": values}


def parse_tables(text: str) -> list[dict]:
    """Markdown tables outside fences. A row of the wrong width is an error."""
    lines = FENCE_RE.sub("", text).splitlines()
    tables, i = [], 1
    while i < len(lines):
        if TABLE_RULE_RE.match(lines[i].strip()) and "|" in lines[i - 1]:
            columns = _cells(lines[i - 1])
            if len(_cells(lines[i])) != len(columns):
                raise FormatError("table rule does not match the header")
            rows = []
            i += 1
            while i < len(lines) and "|" in lines[i]:
                row = _cells(lines[i])
                if len(row) != len(columns):
                    raise FormatError(f"table row does not match the header: {row}")
                rows.append(row)
                i += 1
            if not rows:
                raise FormatError("table has no rows")
            tables.append({"columns": columns, "rows": rows})
        i += 1
    return tables


def parse_answer(answer: str) -> dict:
    """
    Read a final answer (thinking and tool markers already removed).
    Returns {"kind", "error", "chart", "card", "widget", "table", "code", "language"}; error is None when the
    block is well formed. kind is the format the reader sees:
    chart, card, widget, code, table, steps, bullets or plain.
    """
    out = {"kind": "plain", "error": None, "chart": None, "card": None, "widget": None, "table": None, "code": None, "language": None}
    fences = [(lang, re.sub(f"^{indent}", "", body, flags=re.MULTILINE) if indent else body) for indent, lang, body in FENCE_RE.findall(answer)]
    rest = FENCE_RE.sub("", answer)
    try:
        for name, parse in (("chart", parse_chart), ("card", parse_card), ("widget", parse_widget)):
            bodies = [body for lang, body in fences if lang == name]
            if bodies:
                out["kind"] = name
                out[name] = parse(bodies[0])
                return out
        if fences:
            out.update(kind="code", language=fences[0][0], code=fences[0][1])
            if not fences[0][0]:
                raise FormatError("code fence has no language")
            return out
        if "```" in rest:
            opened = re.search(r"```(\w*)", rest).group(1)
            out["kind"] = opened if opened in ("chart", "card", "widget") else "code"
            raise FormatError("fence is never closed")
        if any(TABLE_RULE_RE.match(line.strip()) and "|" in line for line in rest.splitlines()):
            out["kind"] = "table"
            tables = parse_tables(rest)
            if not tables:
                raise FormatError("table has no header")
            out["table"] = tables[0]
            return out
    except FormatError as exc:
        out["error"] = str(exc)
        return out
    if len(re.findall(r"^\d+\. ", rest, re.MULTILINE)) >= 2:
        out["kind"] = "steps"
    elif len(re.findall(r"^ *[-*] ", rest, re.MULTILINE)) >= 2:
        out["kind"] = "bullets"
    return out
