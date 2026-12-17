# Fieldbook: how to run it and demo it to the judges

Fieldbook is a private research agent for polar field teams. It answers only from the PDFs on the laptop, cites a page for every sentence, and says **Not in the library** instead of guessing. Everything runs locally: Qwen2.5 3B on the GPU through Ollama, nomic-embed-text for search, ChromaDB for the index. No internet is needed.

---

## 1. Before the judges arrive (5 minutes)

1. **Start Ollama.** Open the Ollama app from the Start menu. Check it in PowerShell:
   ```powershell
   ollama list
   ```
   You should see `qwen2.5:3b` and `nomic-embed-text`. (Optional, later: `ollama pull gemma3:4b` lets it answer *in* Hindi, Tamil and Telugu; restart the app after.)
2. **Start the app** from the project folder:
   ```powershell
   cd C:\Users\param\Downloads\HackNorth_Mandem_programmers
   $env:FIELDBOOK_DEMO="1"
   .\.venv\Scripts\python.exe -m streamlit run app.py
   ```
   `FIELDBOOK_DEMO=1` adds a **Refusal gate** slider to the sidebar so you can show the gate live. Leave it out for a normal run.
3. Open **http://localhost:8501** and ask one warm-up question (the first answer loads the model and takes a few extra seconds).
4. Keep a spare PDF on the desktop for the upload demo. Any text PDF works, for example a camp or equipment safety sheet.
5. **Turn Wi-Fi off** (or use airplane mode). The top bar should switch to **Offline · local copies**.

If something breaks:
- "I can't reach the local model": Ollama isn't running. Start the Ollama app and ask again.
- "The library index is missing": run `.\.venv\Scripts\python.exe ingest.py` once (about 40 s).

---

## 2. The 5-minute demo script

Say each line in **bold** out loud, then do the action.

### Step 1: It is local and offline (20 s)
**"Wi-Fi is off. Everything you see runs on this laptop's GPU."**
Point at the top bar: `qwen2.5:3b · GPU`, `13 docs · 775 passages`, `Data stays on this laptop`, `Offline · local copies`.

### Step 2: A cited answer (60 s)
Tap **Is mining allowed in Antarctica?**
**"Every sentence has a citation number. Tap a source and the real page opens with the passage highlighted."**
- Click source **1** under the answer. The right panel shows the Madrid Protocol page with the passage in yellow.
- Point at the **Agent run** panel: *Understood → Retrieved evidence (top match and score) → Evidence gate: pass → Wrote the answer locally (GPU, tokens, seconds) → Checked the citations*.

### Step 3: Two jurisdictions (45 s)
Tap **Can I take rock samples home from Svalbard and from Antarctica?**
**"Svalbard is Norwegian law, Antarctica is the Antarctic Treaty. Most chatbots merge them. Fieldbook keeps them apart."**
Point at the two side-by-side cards (Norway / Svalbard and Antarctica) and the **Jurisdiction check** step.

### Step 4: Follow-up and typo (30 s)
Type: `and what about polar bears there?`
**"It understood 'there' from the last question and rewrote it."** Point at the *Follow-up, read as …* note.
Then type: `frostbyte what do i do`. Point at *Spelling fixed: frostbyte → frostbite*, the red **Safety first** box, and *Follow your station's emergency plan*.

### Step 5: It refuses instead of guessing (45 s)
Type: `What is the capital of France?`
**"The best match is below the gate, so the model was never even asked. No guessing."**
Point at **Evidence gate: refuse** in the Agent run panel and the score.
Optional: drag the **Refusal gate** slider in the sidebar down to 0.30 and ask again to show how the gate controls this, then put it back to 0.60.

### Step 6: Upload a new PDF (60 s)
Open **Upload a PDF to the library** under the chat and drop in your spare PDF.
**"New documents are indexed in seconds, and the agent reads them and suggests questions they can answer."**
A message appears: *‹Document› is now in the library…* with suggested questions, each showing its page (`· p.3`). Tap one: the answer cites the new PDF.
(Copying a PDF into the `library` folder works too: it's picked up within 20 seconds.)

### Step 7: Indian languages (45 s)
Type: `क्या अंटार्कटिका में खनन की अनुमति है?` (Is mining allowed in Antarctica?)
**"It reads Hindi, Tamil and Telugu, shows how it understood the question, and answers with the same page citations."**
Point at the *Translated from Hindi* note. Without the optional `gemma3:4b` model the answer comes back in English (the small 3B model's Hindi isn't reliable enough to show). With it installed, the answer appears in the question's language, with the **English original** underneath.

### Step 8: Sync when a link appears (30 s)
Turn Wi-Fi back on and click anywhere in the app (or **Library → Check source links for updates** in the sidebar).
**"When a connection appears, it checks each document's source link, downloads any updated PDF, keeps the old copy, and re-indexes only that file. Then it goes back to working offline."**
The top bar changes to **Online · sources checked HH:MM**.

### Step 9: Voice (optional, 30 s)
Open **Speak instead of typing**, record a question, and press **Read aloud** on the answer. Both use offline models (faster-whisper and Piper).

---

## 3. How to read what's on screen

| On screen | What it means |
|---|---|
| Citation number (blue) | That sentence comes from that source. Every sentence has one. |
| Source buttons | Opens the cited page on the right with the passage highlighted. Prev / Next move through the PDF. |
| **High confidence · 0.80** | The best passage's similarity score. 0.75 and above is green; 0.60 to 0.75 is "check the source". |
| **Evidence gate: pass / refuse** | Below 0.60 it refuses without calling the model. This is what stops made-up answers. |
| **Declined to answer** | The pages were related but none stated the answer, so the model said *Not in the library*. |
| Agent run timings | Retrieval takes about 0.05 s; most of the time is the model writing on the GPU. |
| Jurisdiction cards | Svalbard and Antarctica rules found together, shown separately. |
| Safety first box | Warnings pulled from the answer and the cited pages for safety questions. |

---

## 4. Proving the numbers: the 30-question test

```powershell
.\.venv\Scripts\python.exe eval.py --label "judges demo"
```
It asks all 30 questions in `eval/questions.csv` (25 answerable, 5 deliberately not in the library) and prints one line per question, then a summary such as:

`Correct 23/25 · refusals 5/5 · avg 2.61s`

- **Correct:** it answered *and* cited the right document within one page of the right page. Citing the wrong page counts as wrong.
- **Refusals:** for the 5 trick questions it must say *Not in the library*. A guess counts as wrong.
- Results per question go to `eval/results.csv`; every run is logged in `eval/scores.csv`.

The comparison table (`python sweep.py`, saved in `eval/sweep.md`) shows why RAG plus the gate is needed:

| Setting | Correct | Refusals |
|---|---|---|
| Plain LLM, no library | 0/20 | 4/5 (and 1 invented answer) |
| RAG, chunk 500, no gate | 19/20 | 5/5 |
| RAG + refusal gate (shipped) | 19/20 | 5/5, fastest at 1.3 s |
| + hybrid search + re-ranker | 18/20 | 5/5, 3.7 s |

We tested BM25 hybrid search and a cross-encoder re-ranker. They were slower and slightly worse on this library, so they are switches in `config.py`, off by default. We measured it rather than assuming.

The two known misses: the Svalbard naval-base question (cites the Environmental Protection Act instead of the 1920 Treaty, whose scan has OCR errors) and the Honda start question (right manual, a nearby page).

---

## 5. Likely judge questions

**Does it work without internet?** Yes, completely. Turn Wi-Fi off and ask. The only optional online feature is the source-link sync, which is off when there's no connection.

**Does it pre-generate answers?** No. The PDFs are cut into 775 passages and embedded once. For each question it retrieves the closest passages, checks them against the gate, and the model writes from those passages only.

**How do you stop hallucinations?** Three layers: (1) the evidence gate refuses before the model runs if nothing in the library matches; (2) the prompt only allows text from the passages, and a refusal if they don't state the answer; (3) after generation, every citation is checked against the pages actually retrieved, and invalid ones are fixed or removed.

**Why Qwen2.5 3B?** It fits the RTX 3050's 4 GB of VRAM, runs fully on the GPU, and was the most accurate small model we tried for cited answers.

**What about Hindi, Tamil and Telugu?** Questions in those scripts are detected and translated to English locally before searching. The 3B model's Indian-language writing was unreliable, so it answers in English by default; installing a second local model (`ollama pull gemma3:4b`) switches on answers in the question's language, with citation markers protected so they come back unchanged.

**What happens if the treaties change?** When the laptop gets a connection it checks the source links, downloads changed PDFs, keeps the old copy in `library/_previous/`, and re-indexes only those files.

**Can I add my own documents?** Yes: upload in the app or copy into `library/`. It's indexed in seconds and suggests questions from it.

**Is this legal advice?** No. Every safety answer ends with *Follow your station's emergency plan*, and `sources.md` records each document's source and licence.

---

## 6. Files worth showing

- `answer.py`: retrieval, the evidence gate, prompting and citation checking
- `agent.py`: the conversation layer (follow-ups, typos, languages, suggested questions)
- `ingest.py`: PDF to passages to embeddings
- `sourcesync.py` + `sources.json`: online sync from source links
- `eval.py`, `eval/questions.csv`, `sweep.py`: the measurements
- `sources.md`: where every document came from and its licence


## Your own files: PDFs, code and text

Fieldbook also reads files you add: PDFs, code (.c, .h, .cpp, .py, .js, .java and more) and text (.txt, .md, .csv).
Use **📎** on the left, or *Upload a PDF, code or text file* under the conversation. A sample is in `samples/sensor_logger.c`.

1. Upload `samples/sensor_logger.c`. Fieldbook indexes it in seconds and offers *Explain sensor_logger.c*, *Are there any bugs…?*
2. Ask **"explain this code"**: a structured walkthrough of the functions, each cited to its lines.
3. Ask **"Are there any bugs in add_reading?"**: it finds the `count > MAX_READINGS` off-by-one on line 24.
   Click the source: the right panel shows the code with the cited lines highlighted.
4. Ask **"what is the capital of France?"**: still the polite refusal. Files you add widen what it knows, not what it will guess.

## The icons on the left

| Icon | What it does |
|---|---|
| ✚ | Start a new conversation |
| 📚 | List every document and file in the library |
| 📎 | Open the upload box (PDF, code or text) |
| 🛡️ / ⚠️ | Safety first on / off (warnings in a red box at the top) |
| ? | What Fieldbook can do |

Below them, **Today** lists your questions: click one to reopen its sources. The icons hide while the settings sidebar is open, because the sidebar has the same controls.
