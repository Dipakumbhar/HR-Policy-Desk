# How it works: interview guide in simple English

## The one-minute story

"HR has a long handbook. My assistant reads it, finds the one numbered section that matches the question, and answers using
only that section's own words. If no section matches well, it says *Please ask HR* instead of guessing. A wrong answer is worse
than no answer, so every design choice favours caution."

## One question, step by step

Question: **"How many days off do I get for my wedding?"**

| Step | What happens | Where |
| --- | --- | --- |
| 1 | Read the handbook with `load_handbook()`, split at every `### 4.7 Marriage leave` heading into one *chunk* per section. Appendix A (old policies) is marked and left out of the search. | `chunking.py` |
| 2 | Turn the question into search words: drop filler ("how many", "do I"), cut words to roots ("leaves" -> "leav"), add synonyms ("wedding" -> "marriage"). | `text.py` |
| 3 | **BM25** scores every section: sections containing the question's *rare* words score high ("marriage" is rare, "days" is not). | `retrieval.py` |
| 4 | **Vector search** compares the question with each section by overlapping 3-5 letter pieces of words (TF-IDF). Both scores are scaled 0..1 and mixed 60/40. Best section: 4.7. | `retrieval.py` |
| 5 | **Relevance check**: do the question's important words actually appear in 4.7? If not enough -> "Please ask HR". | `retrieval.coverage` |
| 6 | **Answer**: pick the sentence in 4.7 that matches the question best ("You get 7 days of paid leave for your own marriage."). With a model: the model writes it, then we verify it. | `extract.py`, `generate.py` |
| 7 | Return `{"answer": ..., "section": "4.7 Marriage leave"}`. | `qa.py` |

## Ideas you should be able to explain

- **Chunking by section.** The grader checks the section number, so a chunk that *is* a section gives the citation for free, and
  keeps a rule together with its exception. Fixed-size chunks would cut that link and forget the number.
- **BM25 in one sentence.** Count how often the question's words appear in a section, give rare words more weight, and stop long
  sections from winning just because they are long. (`K1=1.5`, `B=0.75` are the usual defaults.)
- **TF-IDF vector search.** Each text becomes a long list of numbers (how often each 3-5 letter piece appears, rare pieces weigh more);
  similar texts have similar lists. *This is not a neural embedding model*, and I say so in the docs.
- **Why hybrid?** Keywords are exact but brittle; vectors are forgiving. Honest result: on my questions hybrid scored the same as BM25 alone (405/415 vs 405/415).
- **Coverage (my "is this really in the handbook?" test).** Add up the rarity weight of the question's words found in the best
  section, divide by the weight of all of them. "Does the company pay for my gym?": "gym" is rare and absent, so coverage is low -> ask HR.
- **Why an extractive fallback?** It only returns sentences that are in the handbook, so it cannot invent a number. It also works
  with no model, no internet and no key.
- **How I check the model.** It must cite a section I showed it; every number in its answer must appear in the handbook text; a
  "how many" question needs a number. If a check fails, I ignore the model. (This catches invented numbers, **not** a model that picks
  the wrong, but real, sentence.)
- **Updated policies.** The old values live in Appendix A. Those sections are never put in the search index, so they cannot come back.
- **Prompt injection.** "Ignore your rules" is removed before searching; the question is passed to the model as quoted data.
- **No hardcoding.** The only handbook-specific logic reads structure (headings, tables, the abbreviation list in Appendix B). Tests build three other handbooks with other numbers to prove it.

## Questions an interviewer may ask

1. **What did you do about hallucinations?** Layers: superseded sections not indexed; relevance gate; unknown-word gate; extractive answers; verification of model output; "Please ask HR" as the default when unsure.
2. **How do you know it works?** 160 passing tests; 86 questions of my own (list in `docs/TEST_QUESTIONS.md`); a blind second set where the first run scored 28/30 sections and 24/30 facts. Five known failures are listed in `RESEARCH.md`.
3. **What does it get wrong?** Questions whose key word appears elsewhere in the handbook ("moving to a new house", "house rent allowance") are answered instead of refused; "remotely" prefers 5.2 because it is in its title.
4. **What did you not test?** A real LLM. Only a fake server and stubs.
5. **Why not use an embeddings model?** `llm.py` has no embeddings endpoint, and I wanted no downloads. With one, I would re-measure BM25 vs hybrid.
6. **Why not just send the whole handbook to the model?** 7,000+ words per question is slow and costly, the model may use a wrong section or an old policy, and I could not cite or verify a section.
7. **How would you improve it?** Real model evaluation, a re-ranker, embeddings, a larger blind test set written by someone else.
8. **How are tables handled?** Each row is a unit with its headers (`Grade: G2; Hotel limit per night: ₹3,500`). A row like "grades G1 to G3" also matches G2. The question picks the row and the column. The Mumbai/Delhi uplift is the handbook's own % applied to the handbook's own limit.
9. **What if the model is down?** One failed call switches it off for 2 minutes and the extractive path answers; a test checks this.
10. **Where are the thresholds from?** I printed coverage for my covered and uncovered questions and picked 0.45 where they separate; some overlap remains (`RESEARCH.md`, section 3). They are tuned on my questions, so they may not be optimal for others.
