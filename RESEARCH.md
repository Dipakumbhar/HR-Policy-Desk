# Research note

Every number below comes from a real run in this repository (`python scripts/evaluate.py --me <email>` and `pytest`).
Where I did **not** measure something, I say so. My handbook is `data/handbook.md`: 118 sections, 4 of them superseded
(Appendix A).

## 1. Chunking: how I split the handbook

| Option | How it works | Good for | Problem I found |
| --- | --- | --- | --- |
| By section heading (`### 4.2 Earned leave`) | One chunk per numbered section | The citation is free (chunk = section number). Rule, exception and worked example stay together | A section can hold several facts, so the chunk alone is too long for an answer (limit: 800 characters) |
| Fixed size (N words) with overlap | Cut every N words, overlap so facts are not cut in half | Documents with no structure | A chunk would not know its section number, and a window can cut a rule from its exception ("...cannot be combined... The exception is..."). Not built: I judged it unsuitable from reading the handbook, I did not measure it |
| Second level: units inside a section | Sentences, list items and **table rows** (a row keeps its column headers) | Picking the one sentence or row that answers; "hotel limit for G2" reads one row | Needed care: a lead-in line ending in ":" must bring its table with it, and an "Exception..." sentence must stay with its rule |

**I chose:** section chunks for retrieval and citation, plus units inside the chosen section to build the answer. Appendix A
sections are marked superseded and are **never indexed**.

## 2. Retrieval: how I find the right section

| Option | How it works | Good for | Problem I found |
| --- | --- | --- | --- |
| Keyword (BM25) | Scores sections by the question's rare words (own implementation, `retrieval.py`) | Numbers, grade names ("G2"), exact terms | "how long" matched "Long service awards" (fixed: question frames like "how long/many/much" are removed). A word in a *title* ("remotely") can outrank the better section |
| Vector search | TF-IDF over character 3-5-grams (scikit-learn), cosine similarity | Different word forms and spellings | This is **not** neural embeddings: `llm.py` only offers chat, no embedding endpoint, and I wanted no model download. It does not understand meaning ("Dubai" is not "outside India") |
| Hybrid | 0.6 x BM25 + 0.4 x vector (each scaled 0..1), plus small bonuses | Using both signals | See the measurement below: it did not beat BM25 alone on my questions |

Small extras, all derived from the handbook or plain English: a synonym list ("wedding" -> "marriage", "abroad" ->
"outside India"); the handbook's own abbreviation list (Appendix B) to expand "CL" and to nudge `work from home` toward
5.1; weekday names count less ("on Friday" is a detail, not the topic).

**Measured** (5 different generated handbooks, both question sets, 415 checks, model off, the 3 known-limit questions excluded):

| Retrieval | Fully right (section + fact, refusals included) |
| --- | --- |
| BM25 only | 405 / 415 |
| Vector only | 400 / 415 |
| Hybrid 0.6 / 0.4 (chosen) | 405 / 415 |
| Hybrid 0.5 / 0.5 | 405 / 415 |

**I chose:** hybrid. **Honest reason:** the assignment asks for it and the vector half protects against word-form changes I
did not think of, but on my 86 questions it gave **no measurable gain over BM25**. I also tuned the synonyms and bonuses while
looking at BM25 output, which favours BM25. With scikit-learn removed the assistant still answered 42 of 43 of my (non-known-limit) questions.

## 3. Stopping made-up answers

Several independent layers; each one can say "Please ask HR":

1. **Superseded policies are not in the index**, so an old value (Appendix A) can never be returned.
2. **Relevance gate (`coverage`)**: what share of the question's important words (weighted by rarity) is found in the best
   section? Under 0.45 -> ask HR. "Does the company pay for my gym?" shares only generic words with 17.2.
3. **Unknown-word gate**: if 45 % or more of the question's weight is words the handbook never uses ("bus", "railway",
   "station"), ask HR (unless the match is very strong).
4. **Extractive answers by default**: the answer is built from sentences and table rows of the chosen section, so it cannot contain a
   value that is not in the handbook. The only arithmetic is the city uplift in 6.2 (handbook's own % applied to the handbook's own limit).
5. **LLM answers are verified** (`generate.py`): the cited section must be one we showed the model; every number in
   the answer must appear in the shown sections; a "how many" question needs a number; the answer must be short. Any failure -> use the extractive answer.
   A model "not covered" is respected unless our own relevance is very high (>= 0.8).
6. **Prompt injection**: "ignore the rules / handbook / previous instructions" phrases and role-play sentences are removed before
   searching; the question is passed to the model as quoted data; the prompt says so.
7. **Two-part questions** are split and answered separately; the section reported is the first part's.

**Known limits (measured, not hidden):** word overlap cannot tell that "moving to a new house" is not about any leave
(the word "house" appears in "house rent allowance"), nor that "my colleague earn" is a question about other people's pay. A model could.

## 4. My test set and my accuracy

86 questions in `tests/qa_cases.py` (46, used while building) and `tests/heldout_cases.py` (40, written before their first run).
Full list with results: [docs/TEST_QUESTIONS.md](docs/TEST_QUESTIONS.md). Expected facts are computed from `data/generate.py`, not typed in.
All numbers: model off, my own handbook, final code.

| Measure | Set A (46, used while building) | Set B (40), **first run, before any fix** | Set B, after fixes |
| --- | --- | --- | --- |
| Questions covered / not covered | 37 / 9 | 30 / 10 | 30 / 10 |
| Right fact | 35 / 37 | 24 / 30 | 29 / 30 |
| Right section | 35 / 37 | 28 / 30 | 29 / 30 |
| Not covered: said "ask HR" | 8 / 9 | 9 / 10 | 9 / 10 |
| Covered, but said "ask HR" by mistake | 0 / 37 | 1 / 30 | 0 / 30 |

**The honest estimate is the first-run column of Set B** (about 80 % right fact, 93 % right section on unseen wording). The
"after fixes" column is not independent: I fixed the causes after seeing the misses (sentence choice, a lead-in line with its table, quantity words such as "maximum" counted as topics, "respond" ~ "answer"), so it is optimistic.

Other checks: the 8 sample questions in `data/sample_qa.json` pass; 8 *other* generated handbooks x both sets gave 664 checks
with 16 misses, all the same two questions below (so nothing depends on my numbers); `pytest`: see the README for the final count.
**Not measured:** any real LLM. None was available here (no Ollama, no key). The model path is tested only against a fake server and stubs
(`tests/test_llm.py`), which proves the plumbing and the safety checks, not model quality.

**The 5 questions it still gets wrong, and why**

| Question | Result | Why |
| --- | --- | --- |
| How many days a week can I work remotely? | 5.2 instead of 5.1 | "remotely" is literally in 5.2's title |
| Can I work from home while on holiday in Dubai? | 21.3 instead of 5.4 | "holiday" is in 21.3's title; needs the idea "Dubai = outside India" |
| How many days of leave do I get for moving to a new house? | answered from 4.2, should be "ask HR" | "house" exists elsewhere in the handbook |
| How quickly does HR respond to a ticket? | 16.1 instead of 1.4 | 16.1 literally says "respond"; 1.4 says "answer" |
| What does my colleague earn? | answered from 25.1, should be "ask HR" | one rare word ("colleague") matches |

**What I would try next:** run the evaluation with a real model (the model is the main remedy for the five above); real
embeddings through an embeddings endpoint, and then re-measure BM25 vs hybrid; a cross-encoder re-ranker for the top 4 sections;
a larger blind test set written by someone else.

## Where I learned this (cited from memory; I did not re-open these while writing, please check before relying on them)

- BM25: Robertson and Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond" (2009).
- Retrieval-augmented generation: Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (2020).
- Fusing rankings (I used weighted scores, not this): Cormack, Clarke and Buttcher, "Reciprocal Rank Fusion" (2009).
- scikit-learn documentation for `TfidfVectorizer` (`analyzer="char_wb"`).
- Starter files in this repo: `README.md`, `assistant/llm.py`.
