"""Small text helpers: tokenising, stemming, stop words and query expansion.

Everything here is about *English*, not about the handbook. No handbook number or policy is typed in this file.
"""
from __future__ import annotations

import re

# Words that carry no topic ("how", "many", "do", "my"...). We ignore them when matching.
STOPWORDS = set(
    """a an the and or but if then so of to in on at by for from with about into over under as is are was were be been
    being am do does did doing have has had having i me my mine we our you your he she it its they them their this
    that these those there here what which who whom whose when where why how can could will would shall should may
    might must not no yes also any some please tell give need want know get gets got take takes many much more most
    very just than too own per each every other another such only same s t after before during within until while
    exactly really still ever always right correct true read said told heard believe think mean understand someone
    anyone everyone anything something thing things able allowed possible let lets stuff etc
    maximum minimum max min value highest lowest largest biggest smallest""".split()
)

# Plain-English synonyms: an employee may not use the handbook's words. Each key is a word a person might type; the
# values are handbook-style words we add to the search. (Words only: no policy values.)
SYNONYMS = {
    "wedding": ["marriage"], "married": ["marriage"], "marry": ["marriage"], "honeymoon": ["marriage"],
    "death": ["bereavement"], "died": ["bereavement"], "dies": ["bereavement"], "dead": ["bereavement"],
    "funeral": ["bereavement"], "deceased": ["bereavement"], "passed": ["bereavement"],
    "baby": ["maternity", "paternity", "birth"], "newborn": ["maternity", "paternity", "birth"],
    "pregnant": ["maternity"], "pregnancy": ["maternity"], "delivery": ["maternity"], "adopt": ["adoption"],
    "father": ["paternity", "parents"], "dad": ["paternity", "parents"], "mother": ["maternity", "parents"],
    "mom": ["maternity", "parents"], "kids": ["children"], "kid": ["child"], "son": ["child"], "daughter": ["child"],
    "serve": ["notice"], "serving": ["notice"], "quit": ["resign", "notice"], "quitting": ["resign", "notice"], "resignation": ["resign", "notice"],
    "fired": ["employment", "notice"], "terminated": ["employment", "notice"], "sacked": ["employment", "notice"],
    "remote": ["work", "home"], "remotely": ["work", "home"], "wfh": ["work", "home"],
    "vacation": ["leave", "earned"], "pto": ["leave", "earned"], "ill": ["sick"], "unwell": ["sick"],
    "illness": ["sick"], "fever": ["sick"], "doctor": ["medical", "sick"],
    "salary": ["pay", "payment"], "paycheck": ["salary"], "payday": ["salary", "payment"], "paid": ["pay"],
    "wage": ["salary"], "wages": ["salary"], "payslip": ["salary"],
    "ram": ["memory"], "memory": ["ram"], "phone": ["mobile"], "cellphone": ["mobile"], "mobile": ["phone"],
    "wifi": ["internet"], "broadband": ["internet"], "accommodation": ["hotel"], "lodging": ["hotel"],
    "perdiem": ["daily", "allowance"], "food": ["daily", "allowance", "meal"],
    "mileage": ["km", "vehicle"], "bike": ["two-wheeler", "vehicle"], "motorcycle": ["two-wheeler", "vehicle"],
    "scooter": ["two-wheeler", "vehicle"], "car": ["vehicle"], "flight": ["flights", "class"],
    "overtime": ["compensatory", "weekend"], "saturday": ["weekend"], "sunday": ["weekend"],
    "broken": ["damaged"], "cracked": ["damaged"], "theft": ["stolen"], "lost": ["lost"],
    "refer": ["referral"], "referred": ["referral"], "referring": ["referral"], "recommend": ["referral"],
    "appraisal": ["performance", "review"], "rating": ["performance", "review"],
    "course": ["learning", "certification"], "exam": ["certification"], "training": ["learning"],
    "mediclaim": ["health", "insurance"], "hospital": ["health", "insurance"], "medical": ["health"],
    "pf": ["provident", "fund"], "tax": ["income", "tax"], "form16": ["form", "16"],
    "disabled": ["disability", "adjustments"], "disability": ["adjustments"], "wheelchair": ["adjustments"],
    "discrimination": ["equal", "opportunity"], "bullying": ["harassment"], "harassed": ["harassment"],
    "wear": ["dress"], "wearing": ["dress"], "jeans": ["dress"], "clothes": ["dress"], "attire": ["dress"], "uniform": ["dress"],
    "guest": ["visitors"], "guests": ["visitors"], "visitor": ["visitors"],
    "punch": ["attendance"], "clockin": ["attendance"], "late": ["late", "arrival"], "tardy": ["late", "arrival"],
    "reimbursed": ["claim", "expense"], "reimbursement": ["claim", "expense"], "reimburse": ["claim", "expense"],
    "expenses": ["claim"], "bill": ["claim"], "bonus": ["bonus"], "referral": ["bonus"],
    "buy": ["buying"], "purchase": ["buying"], "sell": ["buying"],
    "stay": ["work"], "staying": ["work"], "stays": ["work"],
    "respond": ["answer"], "response": ["answer"], "reply": ["answer"], "replies": ["answer"],
    # "abroad" ideas -> the handbook says "outside India"
    "abroad": ["outside", "india"], "overseas": ["outside", "india"], "foreign": ["outside", "india"],
    "country": ["outside", "india"], "countries": ["outside", "india"], "dubai": ["outside", "india"],
    "usa": ["outside", "india"], "america": ["outside", "india"], "uk": ["outside", "india"],
    "london": ["outside", "india"], "singapore": ["outside", "india"], "germany": ["outside", "india"],
    "europe": ["outside", "india"], "canada": ["outside", "india"], "australia": ["outside", "india"],
    "japan": ["outside", "india"], "international": ["outside", "india"],
}

# Phrases (before tokenising) that should be read as one idea.
PHRASES = [
    # question frames ("how long", "how many") say what KIND of answer is wanted, not what the topic is
    (re.compile(r"\bhow\s+(?:long|many|much|often|soon|early|late|old|far|big|quickly)\b", re.I), " "),
    (re.compile(r"\bper[ -]diem\b", re.I), "perdiem"),
    (re.compile(r"\bcheck[ -]?up\b", re.I), "checkup"),
    (re.compile(r"\btime off\b", re.I), "leave"),
    (re.compile(r"\bpaid time off\b", re.I), "leave"),
    (re.compile(r"\bday off\b|\bdays off\b", re.I), "leave"),
    (re.compile(r"\bpassed away\b|\bpasses away\b|\bpassing away\b", re.I), "died"),
    (re.compile(r"\bclock(?:ing)?[ -]in\b", re.I), "attendance"),
    (re.compile(r"\bf\s*&\s*f\b|\bfnf\b", re.I), "full and final settlement"),
    (re.compile(r"\btwo[ -]wheeler\b", re.I), "twowheeler"),
]

_WORD = re.compile(r"[a-z0-9]+")


def stem(word: str) -> str:
    """Cut a word down to a rough root so 'leaves', 'leave' and 'leaving' all match ('leav').

    This is a tiny home-made stemmer: not perfect, but predictable and easy to explain."""
    if len(word) <= 3 or word.isdigit():
        return word
    if word.endswith("ely") and len(word) > 6:        # remotely -> remote, completely -> complete
        word = word[:-2]
    if word.endswith("ies") and len(word) > 4:
        word = word[:-3] + "y"
    elif word.endswith("ied") and len(word) > 4:
        word = word[:-3] + "y"
    else:
        for suffix in ("ing", "ed", "es", "s"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[: -len(suffix)]
                break
    if word.endswith("e") and len(word) > 3:
        word = word[:-1]
    return word


def tokens(text: str) -> list[str]:
    """Lower-case words and numbers of a text, stemmed. Stop words are kept (callers decide)."""
    return [stem(w) for w in _WORD.findall(text.lower())]


def content_words(text: str) -> list[str]:
    """Raw (unstemmed) lower-case words that are not stop words."""
    return [w for w in _WORD.findall(text.lower()) if w not in STOPWORDS]


def apply_phrases(text: str) -> str:
    for pattern, repl in PHRASES:
        text = pattern.sub(repl, text)
    return text


def expand_abbreviations(text: str, abbreviations: dict[str, str]) -> str:
    """'How many CL do I get' -> '... casual leave ...' using the abbreviations the handbook itself defines (B.1)."""
    for short, long in abbreviations.items():
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(short)}(?![A-Za-z0-9])", long, text, flags=re.I)
    return text


def query_terms(question: str, abbreviations: dict[str, str] | None = None) -> list[dict]:
    """Turn a question into search terms.

    Each term is {"stem": ..., "alts": {stems that count as the same idea}}. A synonym adds *alternatives*, so a
    term counts as found if the section has the word itself or one of its synonyms."""
    text = apply_phrases(expand_abbreviations(question, abbreviations or {}))
    terms, seen = [], set()
    for raw in _WORD.findall(text.lower()):
        if raw in STOPWORDS:
            continue
        s = stem(raw)
        if s in seen:
            continue
        seen.add(s)
        alts = {s} | {stem(x) for syn in SYNONYMS.get(raw, []) for x in _WORD.findall(syn)}
        terms.append({"stem": s, "alts": alts, "raw": raw})
    return terms


def numbers_in(text: str) -> set[str]:
    """All numbers in a text, written without commas: '₹1,50,000' -> '150000'."""
    return set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", text)))
