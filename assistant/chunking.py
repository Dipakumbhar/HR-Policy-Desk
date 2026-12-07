"""Section-based chunking: one chunk = one numbered handbook section ("### 4.2 Earned leave").

Why by section? The question is graded on the section number, so a chunk that IS a section gives us the right
citation for free, and a section is a whole policy (rule + exception + example stay together).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SECTION_ID = r"(?:\d+\.\d+|[A-Z]\.\d+)"
H2 = re.compile(r"^##\s+(?P<title>.+?)\s*$")
H3 = re.compile(rf"^###\s+(?P<sid>{SECTION_ID})\s+(?P<title>.+?)\s*$")


@dataclass
class Chunk:
    sid: str                 # "4.2"
    title: str               # "Earned leave"
    chapter: str             # "Kinds of leave"
    text: str                # the section body, Markdown as written
    superseded: bool = False  # True for Appendix A: old policies, never used as an answer
    units: list = field(default_factory=list)   # filled by split_units(): sentences, list items, table rows

    @property
    def label(self) -> str:
        """The section as the handbook writes it: '4.2 Earned leave'."""
        return f"{self.sid} {self.title}"


def parse_handbook(markdown: str) -> list[Chunk]:
    """Split the handbook text into one Chunk per numbered section."""
    chunks: list[Chunk] = []
    chapter, current, body = "", None, []

    def close():
        if current is not None:
            current.text = "\n".join(body).strip()
            current.units = split_units(current.text)
            chunks.append(current)

    for line in markdown.splitlines():
        m3, m2 = H3.match(line), H2.match(line)
        if m3:
            close()
            title = m3["title"]
            old = "superseded" in chapter.lower() or "superseded" in title.lower()
            current, body = Chunk(m3["sid"], title, chapter, "", old), []
        elif m2 and not line.startswith("###"):
            close()
            current, body = None, []
            chapter = re.sub(r"^\d+\.\s*", "", m2["title"])
        elif current is not None:
            body.append(line)
    close()
    return chunks


def abbreviations(chunks: list[Chunk]) -> dict[str, str]:
    """Read the handbook's own abbreviation list (Appendix B), e.g. '- CL: casual leave (4.1).' -> {'CL': 'casual leave'}."""
    found: dict[str, str] = {}
    for c in chunks:
        if "abbreviation" in c.title.lower():
            for m in re.finditer(r"^-\s*([A-Za-z&]{2,6}):\s*(.+?)(?:\s*\(\d+\.\d+\))?\.?\s*$", c.text, re.M):
                short, long = m.group(1), m.group(2)
                if "&" not in short and len(long.split()) <= 6:
                    found[short] = long
    return found


def abbreviation_routes(chunks: list[Chunk]) -> list[tuple[str, str]]:
    """The handbook's abbreviation list also says WHERE each thing is explained: '- WFH: work from home (5.1).'
    Returns [('work from home', '5.1'), ('casual leave', '4.1'), ...]: phrases that point at a section."""
    routes = []
    for c in chunks:
        if "abbreviation" in c.title.lower():
            for m in re.finditer(r"^-\s*[A-Za-z&]{2,6}:\s*(.+?)\s*\(\s*(" + SECTION_ID + r")\s*\)", c.text, re.M):
                routes.append((m.group(1).lower(), m.group(2)))
    return routes


# ---------------------------------------------------------------- units (finer pieces inside a section)

def split_units(text: str) -> list[dict]:
    """Break a section into small units we can pick from when we write the answer.

    A unit is a dict: kind ('sentence' | 'item' | 'row'), text, block (which paragraph/table/list it belongs to),
    and for rows: header + cells. Tables are read row by row so we can answer "hotel limit for G2" from one row."""
    units: list[dict] = []
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    for bi, block in enumerate(blocks):
        lines = [l for l in block.splitlines() if l.strip()]
        if lines and lines[0].lstrip().startswith("|"):
            units += _table_units(lines, bi)
        elif lines and all(re.match(r"\s*(?:-|\d+\.)\s+", l) for l in lines):
            for l in lines:
                units.append({"kind": "item", "text": re.sub(r"^\s*(?:-|\d+\.)\s+", "", l).strip(), "block": bi})
        else:
            para = " ".join(l.strip() for l in lines)
            for s in split_sentences(para):
                units.append({"kind": "sentence", "text": s, "block": bi})
    return units


def split_sentences(paragraph: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"(])", paragraph.strip())
    return [p.strip() for p in parts if p.strip()]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _table_units(lines: list[str], block: int) -> list[dict]:
    # drop the Markdown separator line (|---|---|)
    rows = [_cells(l) for l in lines if not set(l.replace("|", "").replace(" ", "")) <= {"-", ":"}]
    if len(rows) < 2:
        return [{"kind": "sentence", "text": " ".join(lines), "block": block}]
    header, body = rows[0], rows[1:]
    units = []
    for r in body:
        r = r + [""] * (len(header) - len(r))
        text = "; ".join(f"{h}: {c}" for h, c in zip(header, r))
        units.append({"kind": "row", "text": text, "block": block, "header": header, "cells": r})
    return units


def row_aliases(cells: list[str]) -> str:
    """Extra words that mean the same row. 'Confirmed employee (grades G1 to G3)' also stands for G1, G2 and G3,
    so a question about G2 finds this row even though 'G2' is not written there."""
    out = []
    for m in re.finditer(r"\b([A-Za-z])(\d+)\s+to\s+\1?([A-Za-z]?)(\d+)\b", " ".join(cells)):
        letter, lo, hi = m.group(1), int(m.group(2)), int(m.group(4))
        out += [f"{letter}{n}" for n in range(lo, hi + 1)]
    return " ".join(out)
