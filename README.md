# AZ4C Campus Assignment, Level 4: HR policy assistant

Welcome. This is the level 4 problem in AZ4C's campus drive. It should take **about 15 to 20 hours**, and you have
**4 days** to submit it. You only need free tools: Python 3.10 or newer, Git and a GitHub account. A free local
model (Ollama) is optional.

Level 4 is hard on purpose. **An unfinished solution with clear reasoning can score more than a finished level 1.**
If you run out of time, stop, and write down what works, what doesn't, and what you would do next.

> **Keep the `assistant` folder and its function names as they are.** Our hidden tests run your code through
> them, so a renamed or moved folder can't be graded. Add your own files and modules around them. We grade
> one problem: if you started another level first, delete that level's folder before you hand in.

## The business problem

Tarangini Softworks (a made-up company) has 1,200 employees and a long employee handbook: 25 chapters, over 100
numbered sections, tables and appendices. Every day HR answers
the same questions: "How many leaves do I have?", "Can I work from home on Friday?", "What is the hotel limit in
Pune?". The answers are all in the handbook, but nobody reads it.

HR wants an assistant that:

1. answers **only from the handbook**, never from general knowledge;
2. says **which section** the answer comes from (for example "4.2 Earned leave"), so people can check it;
3. replies **"Please ask HR"** when the handbook doesn't cover the question, instead of guessing.

A wrong answer here is worse than no answer: an employee who is told the wrong notice period can lose money.

## Get started

```bash
python data/generate.py --me your.email@example.com   # use the email your invitation was sent to
pip install -r requirements.txt
python -m pytest            # the sample tests: they fail until you write your code
```

`generate.py` makes **your own** `data/handbook.md` and `data/sample_qa.json`. Every student's handbook has
different numbers, so please use the email your invitation was sent to.

Read the handbook before you write code. Look for the tricky parts: an old policy replaced by a new one, exceptions,
tables, sections that look alike, worked examples.

## Step 1: research first (RESEARCH.md)

Before you build, find out how this is usually done, and fill in `RESEARCH.md` (one page). Compare at least:

- **Chunking:** how to split a long document (by heading, by fixed size, with overlap...). What goes wrong with each?
- **Retrieval:** keyword search (for example BM25), vector search (embeddings), and hybrid (both). Which fits a
  handbook full of numbers and section names?
- **Stopping made-up answers:** how does your assistant know when the handbook doesn't answer the question?
- **Your test set:** write **at least 20 questions** with the right answer and section (include some the handbook
  does not cover, and some phrased differently from the handbook). Report your own accuracy on them.

## Step 2: build the assistant

Write `answer(question)` in `assistant/qa.py`. Its docstring is the contract:

```python
answer("How many earned leaves do I get?")
# {"answer": "You get 18 days of earned leave a year.", "section": "4.2 Earned leave"}

answer("Does the company pay for my gym?")
# {"answer": "The handbook does not cover this. Please ask HR.", "section": None}
```

You choose the method. Some options:

- **No model:** keyword retrieval plus rules to pull out the right sentence. Free, fast, and you can explain every
  answer.
- **With a model:** retrieve the right sections, then ask a model to answer from them only. `assistant/llm.py` calls
  any OpenAI-compatible endpoint (Ollama on your laptop is free; Azure for Students also works). Read its docstring.

You may use any library (list it in `requirements.txt`). Two rules:

- Always read the handbook with `load_handbook()`: we test on a handbook you have not seen (same sections, different
  numbers), so answers typed into your code will be wrong.
- We test with **our own model settings** (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`), so don't hard-code yours, and
  never commit an API key.

## Deliverables

1. A **public GitHub repository** with your code, your own tests in `tests/`, and this README with your notes below.
2. `RESEARCH.md`, filled in.
3. A **video of at most 5 minutes** (screen and voice): run your assistant on a few questions, including one it
   should refuse, and explain one design choice in your own words. Upload it unlisted to YouTube, Loom or Google
   Drive.

## How we score (100 points, plus a level 4 bonus of 15)

| Part | Points |
| --- | --- |
| Hidden tests: 30 questions on a handbook you haven't seen (right fact, right section, "ask HR" when it isn't there) | 50 |
| RESEARCH.md: what you compared, what you chose and why, your accuracy on your own test set | 15 |
| Video | 15 |
| Code quality | 10 |
| Your own tests | 5 |
| README notes and an honest AI-use note | 5 |

In the hidden tests, **a made-up answer to a question the handbook doesn't cover costs you points**; "Please ask HR"
does not. Some questions are phrased differently from the handbook, some have two parts, and some try to trick the
assistant.

## Rules

- Your own work. AI tools (ChatGPT, Copilot, others) are allowed: say how you used them in your notes. Be honest: it
  counts, and you must be able to explain your code in the video.
- Don't edit the generated data files. Don't commit API keys.

## Submit

Push your work to a public GitHub repository, then use the submit link in your invitation email to send us the
repository link and the video link before the deadline.

## Your notes

My notes follow the four things the README must cover: **1. How to run it, 2. What was hard, 3. What I would improve,
4. How I used AI tools.** More detail (pipeline, files, tests, results) is after them.

### 1. How to run it

```bash
python -m venv .venv && .venv\Scriptsctivate          # Windows (use: source .venv/bin/activate on Mac/Linux)
pip install -r requirements.txt
python data/generate.py --me your.email@example.com      # makes data/handbook.md (do not edit it)
python -m pytest                                          # all tests
python -c "from assistant import answer; print(answer('How many casual leaves do I get?'))"
python scripts/evaluate.py --me your.email@example.com    # prints the real accuracy numbers (model off)
```

Optional front ends (they only call `answer()`; the graders do not use them):

```bash
streamlit run app.py     # web chat: Light/Dark theme, source section under every answer, handbook browser
python chat.py           # small terminal chat
```

Using a model (optional; without one the assistant still works and answers from the handbook text directly):

```bash
set LLM_BASE_URL=http://localhost:11434/v1     # Ollama (default). Azure: https://<resource>.openai.azure.com/openai/v1
set LLM_MODEL=llama3.2                          # your model or deployment name
set LLM_API_KEY=...                             # not needed for Ollama. Never commit it: .env is in .gitignore
set HR_ASSISTANT_NO_LLM=1                       # force "no model" (what the tests and evaluate.py use)
```

The code never contains a key or a model name; `assistant/llm.py` (unchanged) reads the three `LLM_*` variables.
If the model is unreachable the assistant stops trying for 2 minutes and answers without it.

### 2. What was hard

- **Updated policies:** Appendix A repeats topics with old values. Solution: never index superseded sections.
- **Tables:** "hotel limit for a manager in Mumbai" needs one row, one column and a 25 % uplift stated in a different sentence.
  Rows are kept with their headers, and "grades G1 to G3" also matches G2.
- **Knowing when not to answer:** word overlap alone cannot separate every case (see known limits). I chose caution: when unsure, "Please ask HR".
- **Not overfitting to my handbook:** expected facts come from `data/generate.py`, tests run on other handbooks.

### 3. What I would improve

Test with a real model; real embeddings and a re-ranker; a larger test set written by another person; better handling of
questions about other people ("what does my colleague earn"). The five questions it still gets wrong are listed in `RESEARCH.md`.

### 4. How I used AI tools (honest note)

I built this with **Claude (Claude Code)** as a pair programmer. Claude wrote the first versions of the code, tests, documents
and the Streamlit page in steps: inspect, retrieval, answering, tests, fixes, docs, UI. All numbers in `RESEARCH.md` come from
commands Claude ran in this repository. Claude also found and fixed bugs when tests failed, and said what it could not verify
(no real model was available).
**I must add here, in my own words, what I personally did and checked before submitting** (for example: read every file,
ran the tests, changed or rejected a suggestion), because the rules say I must be able to explain my code in the video.
A short interview guide is in [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

---

## More detail

### How it works (one question's journey)

1. **`clean_question`**: removes "ignore the rules / handbook" text and role-play sentences (prompt injection).
2. **`split_parts`**: "A and how many B?" becomes two questions; the section reported is the first part's.
3. **Retrieve** (`retrieval.py`): the handbook (always read with `load_handbook()`) is split into one chunk per numbered
   section (`chunking.py`). BM25 + TF-IDF vector search are combined. Appendix A (superseded) is never indexed.
4. **Relevance check**: if the best section does not contain the question's important words -> `"The handbook does not
   cover this. Please ask HR."` with `section: None`.
5. **Answer** (`generate.py`, `extract.py`): if a model is reachable it answers from the retrieved text and we *verify* it
   (cited section was shown, every number is in the handbook, a "how many" question has a number). Otherwise, or if the
   check fails, we **extract** the best sentences / table rows from the section itself, so nothing can be invented.

| File | Job |
| --- | --- |
| `assistant/qa.py` | `answer()`, `load_handbook()`, the pipeline above |
| `assistant/chunking.py` | sections, sentences, table rows, abbreviation list |
| `assistant/retrieval.py` | BM25, vector search, fusion, relevance score |
| `assistant/extract.py` | picks the answer sentences / table rows; the 6.2 city-uplift sum |
| `assistant/generate.py` | the model prompt and the checks on its reply |
| `assistant/text.py` | tokens, stemming, stop words, synonyms (English only, no handbook values) |
| `app.py`, `chat.py` | optional Streamlit web chat and terminal chat (call `answer()` only) |
| `tests/` | `test_sample.py` (starter), `test_qa.py`, `test_llm.py`, question lists |
| `scripts/evaluate.py` | measures accuracy on my question lists |

### Tests

`python -m pytest` -> **160 passed, 9 xfailed** (last run, model off and on-but-unreachable both). The 9 xfails are 3 known-limit
questions x 3 handbooks, marked on purpose and explained in `RESEARCH.md`. The question tests run on **three different generated
handbooks** (fresh numbers, same sections) so a value typed into the code would fail. `tests/test_llm.py` plays the model with
stubs and a fake OpenAI-compatible server: **no real model was used**, so I have not measured how well a real model does.
(`app.py` and `chat.py` were added after that run and are not covered by it.)

### Results (real runs; details in `RESEARCH.md`)

On 40 questions written before running them, the first run was: right section 28/30, right fact 24/30, "ask HR" correct on 9/10,
1 false refusal. After fixing causes: 29/30, 29/30, 9/10, 0. The second set is optimistic because I fixed what it showed.
Five questions are still wrong, listed with reasons in `RESEARCH.md`.
