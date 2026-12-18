# Fieldbook: the Polar Librarian

Offline question answering over 13 polar documents (treaties, laws, field manuals), with page citations and honest refusals.
Built for HackNorth Polar Edition, problem 2.4 "The Polar Librarian".

Ask a question about Antarctic or Svalbard rules, polar field safety or the camp generator.
Fieldbook answers only from the PDFs in `library/`, cites every claim as `[Document, p.N]`,
and says **"Not in the library"** when the documents do not cover the question.
Everything runs on one laptop with a local model, with Wi-Fi off.

## Features

- Answer card with numbered citations; each source shows document, page, passage and a jurisdiction tag (Norway / Svalbard, Antarctic Treaty, Field safety, Equipment).
- Click a citation to open the PDF page with the passage highlighted.
- A clearly different grey "Not in the library" card when the documents do not cover the question.
- "Offline · local model" badge, answer time (target under 10 s) and a confidence meter.
- Safety-first toggle: warnings go in a red box at the top of the answer.
- Two-jurisdiction box when a question touches both Svalbard and Antarctica: the engine fetches the best passages from each place and never merges the two rules.
- Every sentence of an answer carries a `[Document, p.N]` tag; a sentence the model leaves untagged gets the passage it was written from.
- Offline voice: record the question (faster-whisper tiny.en) and hear the answer (Piper en_US-lessac-medium). Nothing leaves the laptop.
- Day, Night and Red (night-vision) themes, high contrast, large-text switch and an in-app dimmer for dark tents.
- Question starter chips, Enter to ask, and "Did you mean…" suggestions from the library's own vocabulary.
- Sidebar list of loaded documents with tags; press and hold to remove one (moves it to `library/_removed/`).
- Works with Wi-Fi off: the Space Grotesk font (SIL OFL) and Lucide icons (ISC) are bundled in `assets/` and `ui_icons.py`.

## Library

13 public PDFs in `library/`: Antarctic Treaty 1959, Madrid Protocol 1991, ATCM Visitor Guidelines 2011, Antarctic Visitor Guidelines,
USAP Peninsula Field Manual 2026, Svalbard Treaty 1920, Svalbard Environmental Protection Act 2001, Svalbard Firearms Guidelines,
UNIS Safety Instruction 2018, UNIS Polar Bear Safety 2023, Aarhus Arctic Fieldwork Guide, RGS Polar Expeditions Manual and the Honda EU2200i manual.

Sources and licences: see `sources.md`.

## Run it

Needs Windows, Python 3.11+, Git and [Ollama](https://ollama.com) with `qwen2.5:3b` and `nomic-embed-text` (`setup.bat` pulls them and the Piper voice).

```bat
git clone <repo-url> fieldbook
cd fieldbook
setup.bat
.venv\Scripts\activate
python ingest.py --reset
streamlit run app.py
```

The app opens at http://localhost:8501. After setup, turn Wi-Fi off: nothing needs the internet.

Test mode without models (UI and scorer only, scores are not real):

```bat
set FIELDBOOK_FAKE=1
streamlit run app.py
```

Demo mode adds a refusal-gate slider under the question box (normal runs use `GATE_THRESHOLD` from `config.py`):

```bat
set FIELDBOOK_DEMO=1
streamlit run app.py
```

## Evaluation

30 questions in `eval/questions.csv`: 25 answerable (about 4 per document, ids 26-30 cover the newer PDFs, and id 6 spans Svalbard + Antarctica) and 5 that are not in the library (ids 21-25).

```bat
python eval.py
python eval.py --no-gate --label "no gate"
```

A question counts as correct when the app answers and cites the gold document within one page of the gold page.
A refusal question counts as correct only when the app refuses. Results go to `eval/results.csv` and `eval/scores.csv`.

Measured on 17 Dec 2026 on the team laptop (RTX 3050, Qwen2.5 3B via Ollama, Wi-Fi off), on the original 25 questions, with `python sweep.py`:

| Setting | Correct | Refusals | Wrong guesses | Avg s |
| --- | --- | --- | --- | --- |
| Plain LLM, no library | 0/20 | 4/5 | 1 | 1.0 |
| RAG, chunk 1000, no gate | 19/20 | 5/5 | 1 | 2.2 |
| RAG, chunk 500, no gate | 19/20 | 5/5 | 1 | 1.6 |
| Chunk 500 + refusal gate | 19/20 | 5/5 | 1 | 1.3 |
| + hybrid search + re-ranker | 18/20 | 5/5 | 1 | 3.7 |
| chunk 500 + gate 0.55 | 19/20 | 5/5 | 1 | 1.8 |
| chunk 500 + gate 0.72 | 19/20 | 5/5 | 1 | 1.3 |

**Shipped setting:** 500-token chunks, dense search with nomic-embed-text, refusal gate at 0.60. On the original 25 questions: **19/20 correct, 5/5 refusals, 1.3 s per answer.** On the full 30-question set (18 Dec 2026): **30/30 with the right source cited (25/25 answers on the right document and page, 5/5 trick questions refused), about 2.9 s per answer.** The test checks the cited page, not the wording, and the team wrote the questions. What got it from 23/25 to 25/25: every passage is indexed with its document's title, treaties and laws are split into one passage per article (an article cut by a page break is finished from the next page), and the duplicate French pages of the 1920 treaty are left out. A flat "No" to a yes/no question is double-checked against the cited passages. Full table: `eval/TEST_RESULTS.md` and `Fieldbook_Test_Results.pdf`.

What the table shows:
- The plain model cannot cite a page, so none of its answers count. It also invented an answer to one out-of-library question.
- On these five out-of-library questions the model also refused when we turned the gate off. The gate still matters: those refusals take 0.1 s instead of an LLM call, and a weak retrieval can never reach the model.
- A cross-encoder re-ranker (ms-marco-MiniLM) and BM25 hybrid search scored lower (18/20) and were 3x slower, so they are off by default. Switch them on with `FIELDBOOK_RERANK=1` and `FIELDBOOK_HYBRID=1`.
- The one miss (id 12, naval bases on Svalbard) is a retrieval miss: the 1920 treaty is an OCR scan that calls the islands "Spitsbergen". A synonym list helps but does not fully fix it.

Test-set note: the questions were written for the first six documents. When the library grew to 13, we accepted the USAP manual's frostbite pages for id 17 and the ATCM and USAP souvenir rules for id 6, because those pages answer the question. Each gold page was checked by hand.

Targets were at least 16/20 correct, 5/5 refusals and under 10 s per answer. All three are met.

## How it works

`ingest.py` reads each PDF page with PyMuPDF, cuts it into 380-word chunks with 60 words of overlap and stores them in Chroma with the document name and page.
`answer.py` embeds the question (with a few in-document synonyms, such as Svalbard to Spitsbergen) and takes the top 5 passages. A question about both Svalbard and Antarctica takes the best two from each place. It refuses before calling the model when the best score is below `GATE_THRESHOLD`. Otherwise Qwen2.5 3B answers from four passages only, and every sentence is tied to a `[doc, page]` tag.
`conflict.py` flags answers whose strong passages come from both jurisdictions. `voice.py` handles offline speech in and out. `sweep.py` produces the table above.
`app.py` is the Streamlit interface and `eval.py` the scorer; both go through `app_backend.py`, the only file to change if `answer.py` returns different field names.

## Team

- Ashwathi Akilan: data and ingestion (`ingest.py`, `highlight.py`, `library/`, `sources.md`)
- P Shreyas: retrieval and model (`answer.py`, `conflict.py`, `config.py`)
- Akhil SB: app and evaluation (`app.py`, `app_backend.py`, `eval.py`, `eval/questions.csv`, `README.md`)

## AI tools used

- Claude (Anthropic): helped plan the build and draft code for the app, the evaluation script and this README. The team reviewed and tested all of it.
- Ollama with Llama 3.2 3B and Qwen 2.5 3B: the local answer models. nomic-embed-text for embeddings.

## Licence

AGPL-3.0 (see `LICENSE`), because Fieldbook uses PyMuPDF, which is AGPL-licensed.
The library documents keep their own licences; see `sources.md`.
