# Final testing and submission checklist

Items marked **[done]** were run and checked in this repository. Items marked **[you]** need you.

## Code and tests
- [x] **[done]** `assistant/` folder and function names kept (`answer`, `load_handbook`, `handbook_path`); `assistant/llm.py` unchanged
- [x] **[done]** Handbook always read through `load_handbook()`; no handbook values in the code (tests use three other generated handbooks)
- [x] **[done]** `answer()` returns exactly `{"answer", "section"}`; answers under 800 characters; "Please ask HR" -> `section: None`
- [x] **[done]** `python -m pytest` -> 160 passed, 9 xfailed (the 9 are 3 known limits x 3 handbooks, explained in `RESEARCH.md`)
- [x] **[done]** 8 sample questions in `data/sample_qa.json` pass
- [x] **[done]** Works with no model reachable (default Ollama address not running) and with `HR_ASSISTANT_NO_LLM=1`
- [x] **[done]** Model path tested with a fake OpenAI-compatible server (uses `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`)
- [ ] **[you]** If you have a model (Ollama or Azure): set the three variables, run `python scripts/evaluate.py --me <email> --llm`, and add the real result to `RESEARCH.md`. I could not run this
- [x] **[done]** `data/generate.py`, `data/handbook.md`, `data/sample_qa.json` not modified (handbook made with the generator, unedited)

## Secrets
- [x] **[done]** No API key in the code (`tests/test_llm.py` scans for key-like text); `.env` is in `.gitignore`
- [ ] **[you]** Before pushing: search your repository for your email and any key; the evaluation commands take your email only on the command line

## Documents
- [x] **[done]** `RESEARCH.md` filled in with real measured numbers (and what was not measured)
- [x] **[done]** README: install, run, tests, results, what was hard, honest AI note
- [ ] **[you]** In the README "How I used AI tools" section, add in your own words what you did and checked
- [x] **[done]** `requirements.txt` updated (pytest, scikit-learn, numpy)
- [x] **[done]** 86 test questions listed with real results in `docs/TEST_QUESTIONS.md`

## Submit
- [ ] **[you]** Delete any other level's folder if you started one (this folder has none)
- [ ] **[you]** Create a **public** GitHub repository, push, and open it in a private window to check what the graders see (the `data/` files are ignored on purpose; `generate.py` stays)
- [ ] **[you]** Clone it into a new folder, run `pip install -r requirements.txt`, `python data/generate.py --me <email>`, `python -m pytest`
- [ ] **[you]** Video, 5 minutes at most, unlisted. Suggested: (1) 20 s problem, (2) run 3 questions: one number, one table ("hotel limit for a manager in Mumbai"), one refusal ("Does the company pay for my gym?"), (3) explain ONE design choice in your own words, e.g. "superseded sections are never indexed" or the relevance check, (4) mention one thing it still gets wrong. Use `docs/HOW_IT_WORKS.md`
- [ ] **[you]** Submit the repository link and the video link with the submit link in your invitation email, before the deadline
