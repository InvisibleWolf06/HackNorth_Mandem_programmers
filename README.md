# Fieldbook: the Polar Librarian

Offline question answering over six polar documents, with page citations and honest refusals.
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
- Two-jurisdiction box when a question touches both Svalbard and Antarctica.
- Day, Night and Red (night-vision) themes, high contrast, large-text switch and an in-app dimmer for dark tents.
- Question starter chips, Enter to ask, and "Did you mean…" suggestions from the library's own vocabulary.
- Sidebar list of loaded documents with tags; press and hold to remove one (moves it to `library/_removed/`).
- Works with Wi-Fi off: the Space Grotesk font (SIL OFL) and Lucide icons (ISC) are bundled in `assets/` and `ui_icons.py`.

## Library

| File | Document |
|---|---|
| `antarctic_treaty_1959.pdf` | Antarctic Treaty 1959 |
| `madrid_protocol_1991.pdf` | Protocol on Environmental Protection to the Antarctic Treaty (Madrid Protocol) 1991 |
| `svalbard_treaty_1920.pdf` | Svalbard Treaty 1920 |
| `svalbard_environmental_protection_act.pdf` | Svalbard Env. Protection Act (2001, English, unofficial) |
| `polar_expeditions_manual.pdf` | RGS Polar Expeditions Manual, 4th ed. 2003 |
| `honda_eu2200i_manual.pdf` | Honda EU2200i generator owner's manual |

Sources and licences: see `sources.md`.

## Run it

Needs Windows, Python 3.11+, Git and [Ollama](https://ollama.com) with `llama3.2:3b`, `qwen2.5:3b` and `nomic-embed-text`.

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

25 questions in `eval/questions.csv`: 20 answerable (about 4 per document, plus one Svalbard + Antarctica question, id 6) and 5 that are not in the library (ids 21-25).

```bat
python eval.py
python eval.py --no-gate --label "no gate"
```

A question counts as correct when the app answers and cites the gold document within one page of the gold page.
A refusal question counts as correct only when the app refuses. Results go to `eval/results.csv` and `eval/scores.csv`.

| Run | Correct (of 20) | Refusals (of 5) | Avg time |
|---|---|---|---|
| No gate (before) | | | |
| With gate (after) | | | |

Targets: at least 16/20 correct, 5/5 refusals, under 10 s per answer.

## How it works

`ingest.py` reads each PDF page with PyMuPDF, cuts it into 380-word chunks with 60 words of overlap and stores them in Chroma with the document name and page.
`answer.py` embeds the question, takes the top 5 passages and refuses when the best score is below `GATE_THRESHOLD`; otherwise the local model answers from those passages only, with citations.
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
