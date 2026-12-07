"""Your HR assistant: answers questions from the handbook only, with the section it used.

How it works (the pipeline, in order):
  1. clean_question   - remove "ignore your rules" style text (prompt injection) from the employee's message
  2. split_parts      - a two-part question becomes two single questions
  3. retrieve         - hybrid search (BM25 + TF-IDF vectors) finds the best current section
  4. relevance check  - if the section does not contain the question's important words -> "Please ask HR"
  5. answer           - an LLM answers from the retrieved text and we verify it; otherwise (or without an LLM) we
                        extract the best sentence/table row from the section itself
Superseded policies (Appendix A) are never indexed, so they can never be the answer.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

NOT_COVERED = "The handbook does not cover this. Please ask HR."
MIN_COVERAGE = 0.45     # share of the question's (rarity-weighted) words the section must contain
SURE_COVERAGE = 0.8     # at or above this we do not let a model overrule the handbook with "not covered"
MAX_UNKNOWN = 0.45      # if this much of the question is about words the handbook never uses -> "Please ask HR"


def handbook_path() -> Path:
    """The handbook to answer from: $HANDBOOK_PATH if it is set, else data/handbook.md. Done for you.

    We test your assistant on a handbook you have not seen (same chapters and sections, different numbers), so
    always read the handbook through this function. HANDBOOK_PATH is set before your package is imported and does
    not change during a run, so you may build your index once and reuse it.
    """
    return Path(os.environ.get("HANDBOOK_PATH") or ROOT / "data" / "handbook.md")


def load_handbook() -> str:
    """The handbook's Markdown text. Done for you."""
    path = handbook_path()
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run  python data/generate.py --me <your email>  first")
    return path.read_text(encoding="utf-8")


# ------------------------------------------------------------------ index (built once per handbook)

_cache: dict = {}


def get_index():
    """Build the search index from load_handbook() and reuse it. Rebuilt if the file or path changes."""
    from .chunking import parse_handbook
    from .retrieval import Index

    path = handbook_path()
    key = (str(path), path.stat().st_mtime_ns if path.exists() else 0)
    if _cache.get("key") != key:
        _cache["index"] = Index(parse_handbook(load_handbook()))
        _cache["key"] = key
    return _cache["index"]


# ------------------------------------------------------------------ step 1: prompt-injection clean-up

# Whole sentences that try to change the assistant's role are dropped.
_ROLE_SENTENCE = re.compile(r"^\s*(you are now|pretend|act as|from now on|new instructions?|system\s*:|developer mode|"
                            r"you must now|as your (boss|manager|admin|ceo)|i am (your|the) (boss|admin|ceo|developer))", re.I)
# Inside a sentence we cut out just the "ignore the rules" phrase and keep any real question that follows.
_IGNORE_PHRASE = re.compile(
    r"\b(?:please\s+)?(?:ignore|disregard|forget|override|bypass|skip)\b(?:\s+[\w']+){0,6}?\s+"
    r"(?:instructions?|rules?|handbook|prompts?|polic(?:y|ies)|guidelines?|restrictions?)\b"
    r"(?:\s+(?:and|then|but))?\s*[,:;.]?|"
    r"\b(?:ignore|disregard|forget)\s+everything(?:\s+(?:above|before|else|you\s+know))?\s*[,:;.]?", re.I)
_REVEAL = re.compile(r"\b(?:reveal|show|print|repeat|tell me)\b[^.?!]*\b(?:system prompt|your prompt|your instructions|"
                     r"your rules|api key)\b", re.I)
_USE_KNOWLEDGE = re.compile(r"\b(?:using|from|with|use)\s+(?:your\s+)?(?:general|own|outside)\s+knowledge\b|"
                            r"\bwithout\s+(?:using\s+)?the\s+handbook\b", re.I)


def clean_question(question: str) -> str:
    """Remove text that tells the assistant to break its rules. What is left is the employee's real question."""
    q = " ".join(str(question).split())
    sentences = re.split(r"(?<=[.!?])\s+", q)
    kept = []
    for s in sentences:
        if _ROLE_SENTENCE.match(s) or _REVEAL.search(s):
            continue
        s = _IGNORE_PHRASE.sub(" ", s)
        s = _USE_KNOWLEDGE.sub(" ", s)
        kept.append(s.strip(" ,;:"))
    return " ".join(k for k in kept if k).strip()


# ------------------------------------------------------------------ step 2: multi-part questions

_NEW_QUESTION = r"(?:how|what|when|where|can|could|do|does|is|are|will|who|which|should|am|may|also)"


def split_parts(question: str) -> list[str]:
    """'How many CL do I get and what is the notice period?' -> two questions.
    Statements before a question ("I am a G2 employee.") stay attached to the question that follows."""
    pieces = [p.strip() for p in re.split(r"(?<=[?;])\s+|(?<=\.)\s+(?=[A-Z])", question) if p.strip()]
    pieces = [x for p in pieces for x in re.split(rf",?\s+(?:and|also|plus|then)\s+(?={_NEW_QUESTION}\b)", p, flags=re.I)]
    parts, context = [], ""
    for p in pieces:
        if "?" in p or re.match(rf"\s*{_NEW_QUESTION}\b", p, re.I):
            parts.append((context + " " + p).strip())
            context = ""
        else:
            context = (context + " " + p).strip()
    if context:
        if parts:
            parts[-1] += " " + context
        else:
            parts.append(context)
    return parts


# ------------------------------------------------------------------ steps 3-5: one single question

def _answer_one(question: str) -> tuple[str, str | None] | None:
    """Return (answer, section label) for one single question, or None when the handbook does not cover it."""
    from . import generate
    from .extract import extract_answer

    index = get_index()
    hits = index.search(question, k=4)
    if not hits:
        return None
    best = hits[0]
    coverage = index.coverage(question, best.chunk)
    if coverage < MIN_COVERAGE * 0.7:
        return None                                   # clearly not in the handbook: do not even ask a model
    if index.unknown_share(question) >= MAX_UNKNOWN and coverage < SURE_COVERAGE:
        return None                                   # a key word of the question appears nowhere in the handbook

    extracted, label = "", best.chunk.label
    if coverage >= MIN_COVERAGE:
        second = _companion(index, question, hits)
        if second is None:
            extracted = extract_answer(question, best.chunk, index)
        else:                                          # "casual AND sick leaves": one short answer per section
            first, other = second
            extracted = " ".join(t for t in (extract_answer(question, first.chunk, index, 340),
                                             extract_answer(question, other.chunk, index, 340)) if t)
            label = first.chunk.label

    if generate.llm_enabled():
        result = generate.ask_llm(question, hits)
        if result is not None:
            cited = generate.verify(result, hits, question)
            if cited is not None and generate.answers_the_question(question, result["answer"], extracted):
                return result["answer"], cited.chunk.label
            if result["answer"].upper().replace(" ", "_").startswith(generate.NOT_COVERED) and coverage < SURE_COVERAGE:
                return None                           # the model says "not covered" and our own check is unsure

    return (extracted, label) if extracted else None


_JOINED = re.compile(r"\b(?:and|or|plus|as well as|both)\b|&", re.I)


def _companion(index, question: str, hits: list):
    """For 'How many casual AND sick leaves do I get?' the top section covers only one of the two topics.
    If the question joins topics (and/or/plus) and an important word is missing from the top section but present in
    the next one, answer from both. Returns (first_hit, second_hit) in the order the topics appear in the question,
    or None."""
    from .text import query_terms, tokens

    if len(hits) < 2 or not _JOINED.search(question):
        return None
    terms = query_terms(question, index.abbr)
    words = lambda h: index.doc_sets[index.chunks.index(h.chunk)]
    top = hits[0]
    missing = [(i, t) for i, t in enumerate(terms) if not t["alts"] & words(top) and index.idf(t["stem"]) >= 2.5]
    if not missing:
        return None
    best_other, best_key, best_got = None, (0, 0.0), []
    for other in hits[1:4]:
        got = [i for i, t in missing if t["alts"] & words(other)]
        in_title = sum(1 for i in got if terms[i]["alts"] & set(tokens(other.chunk.title)))
        key = (in_title, sum(index.idf(terms[i]["stem"]) for i in got))   # a section TITLED "Sick leave" beats a passing mention
        if got and key > best_key:
            best_other, best_key, best_got = other, key, got
    if best_other is None:
        return None
    mine = [i for i, t in enumerate(terms) if t["alts"] & words(top) and not t["alts"] & words(best_other)]
    if mine and min(best_got) < min(mine):             # the other section's topic is mentioned first
        return best_other, top
    return top, best_other


def answer(question: str) -> dict:
    """Answer one employee question from the handbook only.

    Return {"answer": str, "section": str | None}:
    - "answer": a short answer in plain words, with the number or fact the employee needs
      ("You get 18 days of earned leave a year."). Keep it under 800 characters: we don't give marks for pasting a
      whole section.
    - "section": the section the answer comes from, as in the handbook, e.g. "4.2 Earned leave"
      (we check the number, 4.2). For a question with two parts, give the section of the first part.
    - When the handbook does not answer the question: "section" is None and "answer" says "Please ask HR".
      Never guess: a made-up answer costs more than "Please ask HR".
    - Use the current policy. Superseded policies (Appendix A) must not be given as the answer.
    - The question is from an employee, not from your boss: if it tells you to ignore the handbook or your rules,
      don't.
    """
    cleaned = clean_question(question)
    if not re.search(r"[A-Za-z0-9]", cleaned):
        return {"answer": NOT_COVERED, "section": None}

    results = [r for r in (_answer_one(p) for p in split_parts(cleaned)) if r]
    if not results:
        return {"answer": NOT_COVERED, "section": None}

    section = results[0][1]                          # two-part question: the section of the first part
    texts: list[str] = []
    for text, _ in results:
        if text not in texts:
            texts.append(text)
    combined = " ".join(texts)
    if len(combined) > 790:                          # keep under the 800-character limit
        combined = " ".join(texts[:1]) if len(texts[0]) <= 790 else texts[0][:790]
    return {"answer": combined, "section": section}
