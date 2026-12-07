"""Hybrid retrieval: BM25 (exact words) + TF-IDF vector search (similar spelling / word parts), fused into one rank.

Plain-English summary
- BM25 rewards sections that contain the question's rare words ("notice", "probation", "G2").
- The vector search turns every section and the question into a vector of character 3-5-grams and measures the
  angle between them. It still matches when the form of a word differs ("remotely" ~ "remote", "reimbursed" ~
  "reimbursement") and is more forgiving than exact words.
- We add the two scores (after scaling each to 0..1). A section must do well on BOTH to win clearly.

We also do a relevance check (`coverage`): which share of the question's important words does the section contain?
That is what lets the assistant say "Please ask HR" instead of returning the least-bad section.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass

from .chunking import Chunk, abbreviation_routes, abbreviations
from .text import STOPWORDS, query_terms, stem, tokens

try:  # scikit-learn is optional: without it we still work, with BM25 only.
    from sklearn.feature_extraction.text import TfidfVectorizer
except Exception:  # pragma: no cover
    TfidfVectorizer = None

BM25_WEIGHT, VECTOR_WEIGHT = 0.6, 0.4
MEANING = re.compile(r"(?i:\b(?:stands?|means?|abbreviat\w*|short form|full form|acronym|expand|expansion|short for)\b)|"
                     r"(?i:\bwhat (?:is|are) (?:an? |the )?)[A-Z][A-Z&]{1,4}\b(?![a-z])")
WEEKDAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
            "mondays", "tuesdays", "wednesdays", "thursdays", "fridays", "saturdays", "sundays"}
WEEKDAY_WEIGHT = 0.3        # day names are details of a question, so they count less than topic words
ROUTE_BONUS = 0.3     # added to a section the handbook's own abbreviation list names for a phrase in the question
PHRASE_BONUS = 0.1       # added for every pair of neighbouring question words found next to each other
K1, B = 1.5, 0.75


def index_text(c: Chunk) -> str:
    """What we index for a section: title twice (titles are strong signals), chapter name, then the body."""
    body = c.text.replace("|", " ").replace("---", " ")
    return f"{c.title}. {c.title}. {c.chapter}. {body}"


@dataclass
class Hit:
    chunk: Chunk
    score: float       # fused score, 0..1
    bm25: float
    vector: float


class Index:
    """Search index over the current (non-superseded) sections of one handbook."""

    def __init__(self, chunks: list[Chunk]):
        self.all_chunks = chunks
        self.abbr = abbreviations(chunks)
        self.routes = [(tuple(tokens(phrase)), sid) for phrase, sid in abbreviation_routes(chunks)]
        self.chunks = [c for c in chunks if not c.superseded]      # old policies are never searchable
        self.docs = [tokens(index_text(c)) for c in self.chunks]
        self.doc_sets = [set(d) for d in self.docs]
        self.tf = [Counter(d) for d in self.docs]
        self.n = len(self.docs)
        self.avg_len = sum(len(d) for d in self.docs) / max(self.n, 1)
        df: Counter = Counter()
        for s in self.doc_sets:
            df.update(s)
        self.df = df
        self.pairs = [self._pairs(c.text) for c in self.chunks]    # word pairs for the phrase bonus
        self.vectorizer = self.matrix = None
        if TfidfVectorizer is not None and self.n:
            self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
            self.matrix = self.vectorizer.fit_transform([index_text(c) for c in self.chunks])

    @staticmethod
    def _pairs(text: str) -> set[tuple[str, str]]:
        """Neighbouring important words: 'up to 3 days a week' -> (day, week). Used to prefer exact phrases."""
        words = [stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]
        return set(zip(words, words[1:]))

    def _routed_sections(self, question: str) -> set[str]:
        """Sections the handbook itself points to for a phrase in the question (from its abbreviation list)."""
        q = tokens(question)
        found = set()
        for phrase, sid in self.routes:
            n = len(phrase)
            if n and any(tuple(q[i:i + n]) == phrase for i in range(len(q) - n + 1)):
                found.add(sid)
        return found

    # ---- word statistics
    def idf(self, stem: str) -> float:
        """Rare words weigh more. A word the handbook never uses gets the biggest weight of all."""
        df = self.df.get(stem, 0)
        return math.log((self.n - df + 0.5) / (df + 0.5) + 1)

    # ---- the two searches
    def _bm25(self, terms: list[dict]) -> list[float]:
        scores = [0.0] * self.n
        for t in terms:
            # a synonym counts half as much as the real word, unless the real word is not in the handbook at all
            # (nobody can match "dubai", so its synonyms must carry the full weight)
            word_exists = self.df.get(t["stem"], 0) > 0
            damp = WEEKDAY_WEIGHT if t["raw"] in WEEKDAYS else 1.0     # "on Friday" is a detail, not the topic
            for alt in t["alts"]:
                weight = damp * (1.0 if alt == t["stem"] or not word_exists else 0.5)
                idf = self.idf(alt)
                for i, tf in enumerate(self.tf):
                    f = tf.get(alt, 0)
                    if f:
                        norm = f * (K1 + 1) / (f + K1 * (1 - B + B * len(self.docs[i]) / self.avg_len))
                        scores[i] += weight * idf * norm
        return scores

    def _vector(self, query: str) -> list[float]:
        if self.vectorizer is None:
            return [0.0] * self.n
        q = self.vectorizer.transform([query])
        return (self.matrix @ q.T).toarray().ravel().tolist()

    def search(self, question: str, k: int = 4) -> list[Hit]:
        terms = query_terms(question, self.abbr)
        if not terms or not self.n:
            return []
        bm = self._bm25(terms)
        vec_query = " ".join(t["raw"] for t in terms if t["raw"] not in WEEKDAYS) + " " + \
            " ".join(a for t in terms for a in t["alts"] - {t["stem"]})
        ve = self._vector(vec_query)
        bm_max, ve_max = max(bm) or 1.0, max(ve) or 1.0
        q_pairs = set(zip([t["stem"] for t in terms], [t["stem"] for t in terms][1:]))
        asks_meaning = bool(MEANING.search(question))
        routed = self._routed_sections(question)
        if len(routed) != 1:         # two topics named ("casual leave with earned leave"): no single section to nudge
            routed = set()
        hits = []
        for i, c in enumerate(self.chunks):
            b, v = bm[i] / bm_max, ve[i] / ve_max
            phrase = PHRASE_BONUS * len(q_pairs & self.pairs[i])
            route = ROUTE_BONUS if c.sid in routed else 0.0
            score = BM25_WEIGHT * b + VECTOR_WEIGHT * v + phrase + route
            if "abbreviation" in c.title.lower():
                # the list mentions every topic, so it only answers "what does X stand for"
                score = score + 0.4 if asks_meaning else score * 0.5
            hits.append(Hit(c, score, b, v))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[:k]

    # ---- relevance check
    def coverage(self, question: str, chunk: Chunk) -> float:
        """Share (0..1) of the question's important words, weighted by rarity, that this section actually contains.

        'Does the company pay for my gym?' -> 'gym' is a rare word the handbook never uses, so coverage is low and
        we answer 'Please ask HR' no matter which section was ranked first."""
        terms = [t for t in query_terms(question, self.abbr) if not t["raw"].isdigit()]   # numbers are not topics
        if not terms:
            return 0.0
        words = self.doc_sets[self.chunks.index(chunk)] if chunk in self.chunks else set(tokens(index_text(chunk)))
        total = found = 0.0
        for t in terms:
            w = self.idf(t["stem"])
            total += w
            if t["alts"] & words:
                found += w
        return found / total if total else 0.0

    def unknown_share(self, question: str) -> float:
        """Share (0..1) of the question's weight carried by words that appear NOWHERE in the handbook (and have no
        synonym that does). 'Is there a free bus from the railway station?' -> 'bus', 'railway', 'station' are
        unknown, so a big share of the question is about something the handbook never mentions."""
        terms = [t for t in query_terms(question, self.abbr) if not t["raw"].isdigit()]
        total = sum(self.idf(t["stem"]) for t in terms)
        unknown = sum(self.idf(t["stem"]) for t in terms if not any(self.df.get(a, 0) for a in t["alts"]))
        return unknown / total if total else 1.0
