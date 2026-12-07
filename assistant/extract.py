"""Extractive answers: pick the best sentences / table rows *from the handbook section* and return them.

This is the no-model path. Because every word comes from the handbook, it cannot invent a value. It is also the
safety net when the LLM is not reachable or gives an answer we cannot verify.
"""
from __future__ import annotations

import re

from .chunking import Chunk, row_aliases
from .retrieval import Index
from .text import query_terms, tokens

MAX_CHARS = 700            # the contract says under 800; stay clear of the edge
RELATED = 0.5          # a unit scoring at least this share of the best unit is added to the answer
GAP_IDF = 3.0              # a question word at least this rare, missing from the chosen units, pulls in a unit
FOLLOW_UP = re.compile(r"^(the exception|exception|however|but |unless|except|otherwise|this does not|it does not)", re.I)
QUANTITY = re.compile(r"\bhow (many|much|long|often|soon|early|late|old)\b|\b(limit|amount|rate|allowance|cap|"
                      r"maximum|minimum|percent|percentage|fee|cost|price)\b", re.I)


def _unit_tokens(unit: dict) -> set[str]:
    extra = row_aliases(unit["cells"]) if unit["kind"] == "row" else ""
    cells = " ".join(unit["cells"]) if unit["kind"] == "row" else unit["text"]
    return set(tokens(cells + " " + extra))


def _score(unit: dict, terms: list[dict], index: Index, quantitative: bool) -> float:
    words = _unit_tokens(unit)
    header = set(tokens(" ".join(unit.get("header", []))))
    s = 0.0
    for t in terms:
        w = index.idf(t["stem"])
        if t["alts"] & words:
            s += w
        elif t["alts"] & header:
            s += 0.5 * w
    if quantitative and re.search(r"\d", unit["text"]):
        s *= 1.25
    # "Trains: AC 2-tier for all grades." - a unit that starts with a label the question mentions answers it directly
    label = unit["text"].split(":", 1)[0] if ":" in unit["text"][:30] else ""
    if label and any(t["alts"] & set(tokens(label)) for t in terms):
        s *= 1.3
    return s


def _row_text(unit: dict, columns: list[int]) -> str:
    return "; ".join(f"{unit['header'][i]}: {unit['cells'][i]}" for i in columns)


def _pick_rows(units: list[dict], terms: list[dict], index: Index) -> tuple[list[dict], list[int]]:
    """From one table, choose the rows and columns the question is about."""
    rows = [u for u in units if u["kind"] == "row"]
    row_scores = []
    for r in rows:
        words = _unit_tokens(r)
        row_scores.append(sum(index.idf(t["stem"]) for t in terms if t["alts"] & words))
    top = max(row_scores)
    # rows that match the question (a question about "G2 and G4" matches two rows); no match at all -> every row
    chosen = [r for r, s in zip(rows, row_scores) if s >= 0.6 * top] if top > 0 else rows
    header = rows[0]["header"]
    # columns whose header the question mentions ("hotel limit" -> the hotel column); the first column names the row
    cols = [i for i, h in enumerate(header) if any(t["alts"] & set(tokens(h)) for t in terms)]
    cols = sorted(set([0] + cols))
    if len(cols) == 1:                     # no column asked for: give the whole row
        cols = list(range(len(header)))
    return chosen, cols


def _uplift(question: str, sentence: str, rows: list[dict], cols: list[int]) -> str:
    """'In Mumbai, Delhi and Bengaluru, the hotel limits above are 25% higher.' + a question about Mumbai + a row
    with a hotel limit -> work out the higher limit. Pure arithmetic on numbers printed in the handbook."""
    m = re.search(r"^(?:In|At|For)\s+(.+?),\s+(?:the|all)\b.*?(\d+(?:\.\d+)?)%\s+higher", sentence)
    if not m or len(rows) != 1:
        return ""
    places = [p.strip().lower() for p in re.split(r",| and ", m.group(1)) if p.strip()]
    if not any(p in question.lower() for p in places):
        return ""
    pct = float(m.group(2))
    for i in cols:
        h = rows[0]["header"][i].lower()
        num = re.search(r"₹\s*([\d,]+)", rows[0]["cells"][i])
        if num and any(w in sentence.lower() for w in h.split()[:2]):
            base = int(num.group(1).replace(",", ""))
            new = base * (100 + pct) / 100
            return (f"So in {m.group(1)} the {rows[0]['header'][i].lower()} for {rows[0]['cells'][0]} is "
                    f"₹{new:,.0f} ({pct:g}% more than ₹{base:,}).")
    return ""


def extract_answer(question: str, chunk: Chunk, index: Index, max_chars: int = MAX_CHARS) -> str:
    """The best short answer to `question` using only the text of `chunk`."""
    terms = query_terms(question, index.abbr)
    units = chunk.units
    if not units:
        return ""
    quantitative = bool(QUANTITY.search(question))
    scores = [_score(u, terms, index, quantitative) for u in units]
    best = max(range(len(units)), key=lambda i: scores[i])
    if scores[best] <= 0:
        return ""

    chosen: set[int] = {best}
    # other strongly matching pieces (e.g. a table row and the sentence about city uplift)
    for i in sorted(range(len(units)), key=lambda i: -scores[i]):
        if i != best and scores[i] >= RELATED * scores[best] and len(chosen) < 3:
            chosen.add(i)
    # gap filling: an important question word that no chosen unit contains ("price") pulls in the unit that has it
    for _ in range(2):
        covered = set().union(*(_unit_tokens(units[i]) for i in chosen))
        gaps = [t for t in terms if not t["alts"] & covered and index.idf(t["stem"]) >= GAP_IDF]
        if not gaps or len(chosen) >= 3:
            break
        gain = lambda i: sum(index.idf(t["stem"]) for t in gaps if t["alts"] & _unit_tokens(units[i]))
        pick = max((i for i in range(len(units)) if i not in chosen), key=gain, default=None)
        if pick is None or gain(pick) == 0:
            break
        chosen.add(pick)
    # an exception or limit written right after a chosen sentence belongs to it
    for i in sorted(chosen):
        j = i + 1
        while j < len(units) and units[j]["kind"] == "sentence" and units[j]["block"] == units[i]["block"] \
                and FOLLOW_UP.match(units[j]["text"]):
            chosen.add(j)
            j += 1
    # a lead-in line that ends with ":" introduces a table or list: take what it introduces too
    for i in sorted(chosen):
        if units[i]["text"].rstrip().endswith(":") and i + 1 < len(units) and units[i + 1]["kind"] in ("row", "item"):
            chosen.add(i + 1)

    pieces: list[str] = []
    done_blocks: set[int] = set()
    sentences_for_uplift = [units[i]["text"] for i in sorted(chosen) if units[i]["kind"] == "sentence"]
    for i in sorted(chosen):
        u = units[i]
        if u["kind"] == "row":
            if u["block"] in done_blocks:
                continue
            done_blocks.add(u["block"])
            table = [x for x in units if x["kind"] == "row" and x["block"] == u["block"]]
            rows, cols = _pick_rows(table, terms, index)
            pieces += [_row_text(r, cols) + "." for r in rows]
            for s in sentences_for_uplift:
                extra = _uplift(question, s, rows, cols)
                if extra:
                    pieces.append(extra)
        else:
            pieces.append(u["text"] if u["text"].endswith((".", "!", "?", ":")) else u["text"] + ".")
    text = " ".join(pieces)
    while len(text) > max_chars and len(pieces) > 1:       # drop the last piece rather than cut mid-sentence
        pieces.pop()
        text = " ".join(pieces)
    return text[:max_chars].rstrip()
