"""agent.py: the conversation layer between the chat UI and the answer engine.  Owner: P Shreyas (B).

respond(message, history) decides what kind of turn this is, then acts:
  * empty, greeting, thanks, "what can you do", "what's in the library"  -> a short helpful reply, no search
  * a follow-up ("and in Antarctica?", "why?")                           -> merged with the previous question
  * a typo ("frostbyte")                                                  -> corrected from the library's words
  * Hindi / Tamil / other scripts                                         -> translated to English locally, answered,
                                                                             answer translated back (tags kept)
  * anything else                                                         -> app_backend.ask(), with a cache so a
                                                                             repeated question answers instantly
Every reply is a dict the UI can draw: kind ("chat" | "answer"), text, and for answers the full engine result.
Everything runs on the laptop: the translation uses the same local model.
"""
from __future__ import annotations

import os

import config
import re
import time

import app_backend as fb

MAX_CHARS = 600            # longer messages are cut for the search; the user is told
_CACHE: dict = {}

GREETING = re.compile(r"^\s*(hi+|hello+|hey+( there)?|hiya|yo|sup|howdy|greetings|good (morning|afternoon|evening|day)|"
                      r"namaste|vanakkam|hola|bonjour|ciao|privet|привет|你好|नमस्ते)\b[\s!.?,]*(fieldbook|there|bot|buddy)?[\s!.?]*$", re.I)
THANKS = re.compile(r"^\s*(thanks?( a lot| so much)?|thank you( so much)?|thx|ty|ok(ay)?|cool|great|nice|perfect|got it|"
                    r"awesome|good job|well done|amazing|that helps|helpful)\b[\s!.?]*(fieldbook)?[\s!.?]*$", re.I)
BYE = re.compile(r"^\s*(bye|goodbye|see you|see ya|good night|gn|later|cya)\b[\s!.?]*$", re.I)
HOWRU = re.compile(r"^\s*(how are you|how r u|how('?s| is) it going|how do you do|what'?s up|wassup|you ok)\b[\s!.?]*$", re.I)
OFFLINE_Q = re.compile(r"\b(do you|does it|does this|does fieldbook) (need|use|require) (the )?(internet|wifi|wi-fi|network|cloud|connection)\b|"
                       r"\b(are|is) (you|it|this) (online|offline|private|local)\b|\bwhere (is|does) my data\b|"
                       r"\bwhat model\b|\bwhich (model|llm|ai)\b|\bwho (made|built|created|developed) (you|this|fieldbook)\b", re.I)
HELP = re.compile(r"\b(what (can|do|could|should) (you|i) (do|ask)(?: here| with you| with this| with fieldbook| for me)?(?=\s*[?!.]*$)|what can i use you for|what are you (for|good at|able to do)|"
                  r"what do you (do|know)(?=\s*[?!.]*$)|what(?: is|'s| s|s) (this|that|fieldbook|this app|this tool|this thing)|"
                  r"^\s*(help|help me|i need help|menu|start|commands)\s*[?!.]*$|how (do|does|can) (this|it|fieldbook|you) (work|help)|how (do|can|should) i (use|start)(?: (?:this|it|fieldbook|you|the app|this app|here))?(?=\s*[?!.]*$)|"
                  r"who are you|what are you|what is your (job|purpose|name)|tell me about (yourself|you|fieldbook)|"
                  r"your (features|capabilities|abilities)|^\s*(capabilities|features|instructions|how to use( this| it| fieldbook)?)(?=\s*[?!.]*$)|getting started|"
                  r"introduce yourself|what can i ask)\b", re.I)
LIBRARY = re.compile(r"\b(what|which) (documents|docs|pdfs|files|sources|books)\b|\bwhat('?s| is) in (the|your) library\b|"
                     r"\blist (the )?(documents|library|sources)\b", re.I)
FOLLOW = re.compile(r"^\s*(and|also|what about|how about|and what about|what if|why|how so|in that case|"
                    r"same for|is that|does that|can i also|then)\b", re.I)
PRONOUN = re.compile(r"\b(it|that|this|those|these|there|them|they)\b", re.I)
SCRIPTS = {"Hindi": r"[ऀ-ॿ]", "Tamil": r"[஀-௿]", "Telugu": r"[ఀ-౿]", "Russian": r"[Ѐ-ӿ]",
           "Chinese": r"[一-鿿]", "Norwegian": r"[æøåÆØÅ]"}
# Latin-script languages are told apart by their common words.
LATIN = {
    "Spanish": r"[¿¡ñ]|\b(el|los|las|está|están|puedo|cómo|qué|cuál|dónde|para|por|una|del|hay|se puede|permitida?|si|debo|hacer|puede|cuándo)\b",
    "French": r"\b(le|la|les|est|des|une|un|pour|dans|je|peux|puis-je|peut-on|est-ce|où|avec|sont|du|au|aux|comment|quel|quelle|quoi|faire|que|ne|pas|qu'|l'|d')|[çœ]|\bà\b",
    "Italian": r"\b(il|lo|gli|è|della|nel|nella|posso|come|cosa|che|sono|una|degli|dove|perché|consentit[ao]|devo|fare|si può|quando|un|per)\b",
}
ENGLISH = r"\b(the|is|are|can|what|how|do|does|of|in|to|for|and|should|allowed|must|my|when|where)\b"
LANG_NAMES = {"Chinese": "Simplified Chinese"}       # what the model is asked to write


def _translator() -> str | None:
    """A multilingual local model for Hindi / Tamil / Telugu, if one is installed (see config.TRANSLATE_MODEL)."""
    import config
    want = getattr(config, "TRANSLATE_MODEL", None)
    return want if want and want in fb.MODELS_ALL else None


TRANSLATOR = _translator()
# Without a multilingual model the 3B chat model's Indian-language output is unreadable: read, but answer in English.
EXPERIMENTAL = set() if TRANSLATOR else {"Tamil", "Hindi", "Telugu"}
LANG_NOTE = ("{lang} answers need the optional language model, which isn't installed on this laptop yet. The small "
             "offline model can't write {lang} reliably, so here is the answer in English.")

EXAMPLES = [
    "Can I take rock samples home from Svalbard and from Antarctica?",
    "What should I do about frostbite?",
    "How far must I stay from a polar bear in Svalbard?",
    "Is mining allowed in Antarctica?",
    "The generator will not start. What should I check?",
    "How should a team cross a glacier with crevasses?",
]


def chat(text: str) -> dict:
    return {"kind": "chat", "text": text}


def library_text() -> str:
    docs = fb.loaded_docs()
    if not docs:
        return "The library is empty. Add PDFs with **Add PDFs** in the sidebar and I will index them."
    lines = "\n".join(f"- **{d['label']}** ({d['tag']}, {d['pages']} pages)" for d in docs)
    return f"I can answer from these {len(docs)} documents, all on this laptop:\n\n{lines}"


def help_text() -> str:
    return ("I'm **Fieldbook**, an offline assistant for polar field teams, running entirely on this laptop. "
            "Here's what I do:\n\n"
            "- **Answer field questions** about Antarctic and Svalbard rules, permits, field safety, wildlife and the "
            "camp generator, from the 13 trusted documents in my library.\n"
            "- **Cite every sentence** with the page it came from, and show you that page on the right.\n"
            "- **Say so when I don't know**, rather than guess.\n"
            "- **Keep Svalbard and Antarctic rules apart** when they differ.\n"
            "- **Read your own files**: PDFs, code and text you upload.\n\n"
            "Try: *" + EXAMPLES[0] + "* You can also ask follow-ups like *and what about Antarctica?*, "
            "speak your question with the mic, or ask in Spanish, French, Italian, Russian or Chinese.\n\n"
            "**Your own files:** add a PDF or a code or text file (.c, .h, .py, .txt, .md…) with *Upload a file*. "
            "Then ask *summarise this file*, *explain this code*, or any question about it; answers cite the page, "
            "or the line for code.")


def language_of(text: str) -> str | None:
    for lang, pat in SCRIPTS.items():
        if lang != "Norwegian" and re.search(pat, text):
            return lang
    en = len(re.findall(ENGLISH, text, re.I))
    scores = {lang: len(re.findall(pat, text, re.I)) for lang, pat in LATIN.items()}
    lang, best = max(scores.items(), key=lambda kv: kv[1])
    return lang if best >= 2 and best > en else None


def _script_ok(text: str, lang: str) -> bool:
    """Small models sometimes drift into another script mid-answer (Russian turning into Chinese)."""
    body = re.sub(r"\[[^\[\]]+\]", "", text)
    if lang != "Chinese" and re.search(r"[一-鿿]", body):
        return False
    if lang == "Russian" and len(re.findall(r"[Ѐ-ӿ]", body)) < 0.5 * len(re.findall(r"[A-Za-zЀ-ӿ]", body)):
        return False
    return True


def _llm(prompt: str, model: str | None, **opts) -> str:
    import config
    from llm_backend import ollama
    msgs = [{"role": "user", "content": prompt}]
    options = {"temperature": 0, **opts}
    try:
        r = ollama.chat(model=model or config.LLM_MODEL, options=options, messages=msgs)
    except Exception as e:  # noqa: BLE001  picked model not pulled
        if "not found" not in str(e).lower():
            raise
        r = ollama.chat(model=config.FALLBACK_MODEL, options=options, messages=msgs)
    return r["message"]["content"].strip()


def to_english(text: str, lang: str, model: str | None) -> str:
    return _llm(f"Translate this {lang} question into English. Reply with the English question only.\n\n{text}",
                TRANSLATOR or model)


def looping(text: str) -> bool:
    """A small model sometimes repeats itself; spot any 3-word run that appears 4+ times."""
    w = text.split()
    runs = [" ".join(w[i:i + 3]) for i in range(len(w) - 2)]
    return any(runs.count(r) >= 4 for r in set(runs))


def from_english(text: str, lang: str, model: str | None) -> str:
    """Translate the answer; citation tags are swapped for [1], [2]… first so they come back unchanged."""
    tags = []

    def hold(m):
        tags.append(m.group(0))
        return f"[{len(tags)}]"
    plain = re.sub(r"\[[^\[\]]+?, p\.\d+\]", hold, text)
    out = _llm(f"Translate this answer into natural, simple {LANG_NAMES.get(lang, lang)} for a field team. Keep the markers [1], [2] and so on "
               f"exactly where they are, and keep names of documents, treaties and numbers as they are. "
               f"Reply with the translation only.\n\n{plain}", TRANSLATOR or model,
               repeat_penalty=1.15, num_predict=min(1800, 12 * len(plain.split()) + 100))
    if looping(out) or not _script_ok(out, lang):
        out = _llm(f"Translate into {LANG_NAMES.get(lang, lang)} only. Use only {LANG_NAMES.get(lang, lang)} words and script; "
                   f"keep the markers [1], [2] exactly. Reply with the translation only.\n\n{plain}",
                   TRANSLATOR or model, repeat_penalty=1.15, num_predict=min(1800, 12 * len(plain.split()) + 100))
    if looping(out) or not _script_ok(out, lang):
        raise ValueError("translation went into a loop or the wrong script")
    return re.sub(r"\[(\d+)\]", lambda m: tags[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(tags) else "", out)


PLACES = ["svalbard", "antarctica", "arctic", "greenland", "norway", "spitsbergen", "iceland", "canada", "alaska"]


def standalone(message: str, prev: str, model: str | None) -> str:
    """Turns a follow-up into a full question with the local model ("and Antarctica?" -> "Can I ... in Antarctica?")."""
    try:
        out = _llm("Earlier question: " + prev + "\nFollow-up: " + message + "\n\nRewrite the follow-up as one complete, "
                   "standalone question in English. Keep the earlier topic, but whatever the follow-up names (a new place, "
                   "item or condition) replaces the matching part of the earlier question. Words like there, it, that "
                   "or those point back to the earlier question's place or item, so write that place or item out in full. Never add a place that "
                   "neither question mentions. Reply with the question only.",
                   model)
        out = out.strip().strip('"').splitlines()[0].strip()
        said = (prev + " " + message).lower()
        if any(p in out.lower() and p not in said for p in PLACES):      # the model invented a place
            places = [p.title() for p in PLACES if p in prev.lower()]
            out = re.sub(r"\bthere\b", "in " + " and ".join(places), message, flags=re.I) if places else ""
        return out if 3 <= len(out.split()) <= 60 else f"{message} ({prev})"
    except Exception:  # noqa: BLE001
        return f"{message} ({prev})"


_WORDS = None


def known(topic: str) -> bool:
    """True if some word of the topic appears in the library (so 'asdfgh' is treated as gibberish)."""
    global _WORDS
    if _WORDS is None:
        import answer
        _WORDS = {w for t in answer.store()["texts"] for w in re.findall(r"[a-z]{3,}", t.lower())}
    return any(w in _WORDS for w in re.findall(r"[a-z]{3,}", topic.lower()))


def suggestions(topic: str) -> list[str]:
    t = topic.lower()
    return [f"What are the rules about {t} in Svalbard?", f"What are the rules about {t} in Antarctica?",
            f"What safety steps does the manual give for {t}?", f"What should I do if something goes wrong with {t}?"]


OFFENSIVE = re.compile(r"\b(idiot|stupid|dumb|moron|fool|ugly|shut up|hate you|loser|bitch|bastard|fuck\w*|shit\w*|"
                       r"porn|sex\w*|kill (him|her|them|you)|chutiya|pagal|bewakoof)\b", re.I)
SMALLTALK = re.compile(r"\b(joke|funny|weather today|your name|how are you|love me|girlfriend|boyfriend|cricket|movie|"
                       r"song|recipe|stock|bitcoin|homework|capital of|prime minister|president of|who won)\b", re.I)
POLITE_NO = ("Sorry, that isn't something I can answer. I only answer questions about the polar documents in this "
             "library: Antarctic and Svalbard rules, permits, field safety, expeditions and the camp generator.")
DOMAIN = re.compile(r"\b(antarctic\w*|arctic|svalbard|spitsbergen|polar|treaty|protocol|permit\w*|expedition\w*|field\w*|"
                    r"glacier\w*|crevasse\w*|ice|snow\w*|frostbite|hypotherm\w*|whiteout|bear\w*|seal\w*|penguin\w*|"
                    r"wildlife|rock\w*|sample\w*|mining|mineral\w*|waste|camp\w*|tent\w*|generator\w*|honda|fuel|"
                    r"engine|oil|spark|choke|firearm\w*|rifle\w*|flare\w*|boat\w*|sledge\w*|snowmobile\w*|helicopter|"
                    r"station|base|research|scientist\w*|visitor\w*|tourist\w*|environment\w*|safety|emergency|"
                    r"injur\w*|first aid|cold|weather|storm|blizzard|radio)\b", re.I)


def on_topic(question: str, model: str | None = None) -> bool:
    """Is this about the library at all? Cheap checks first, then a one-word answer from the local model."""
    if OFFENSIVE.search(question):
        return False
    if DOMAIN.search(question) and not SMALLTALK.search(question):
        return True
    import answer
    hits = answer.retrieve(question)
    best = answer.evidence(hits)
    if best >= 0.78 and not SMALLTALK.search(question):
        return True
    mine = user_docs()
    if mine and any(h["doc"] in mine and h["score"] >= 0.62 for h in hits[:3]) and not SMALLTALK.search(question):
        return True                                   # clearly about a file the user added
    extra = (" They also hold these files the user added: " + ", ".join(sorted(mine)[:12]) + ".") if mine else ""
    try:
        verdict = _llm("A librarian holds only these documents: the Antarctic Treaty, the Madrid Protocol, the Svalbard "
                       "Treaty and Svalbard environmental law, polar field-safety manuals, visitor guidelines, polar bear "
                       "and firearm guidance, and a Honda generator manual." + extra + "\nQuestion: " + question +
                       "\nCould these documents answer it? Reply with one word: yes or no.", model, num_predict=3)
    except Exception:  # noqa: BLE001  model down: let the evidence gate decide
        return True
    return verdict.strip().lower().startswith("y")


FILE_TASK = re.compile(r"\b(summari[sz]e|summary|overview|tl;?dr|key points|main points|outline|explain|walk me through|"
                       r"describe|what does (this|the|it)\b|what is (this|the) (file|code|document|pdf|program|script)|"
                       r"how does (this|the|it) (file |code |program |script )?work|review|find (the )?bugs?|any bugs)\b", re.I)
THIS_FILE = re.compile(r"\b(this|that|the|my|uploaded|new|last) (file|code|document|doc|pdf|program|script|source)\b|"
                       r"\b(it|this)\b", re.I)
VAGUE = re.compile(r"^\s*(what are the rules|rules|tell me (more|everything|something)|explain|info(rmation)?|details|"
                   r"more|help me|what should i do|what do i need|anything else)\s*[?.!]*\s*$", re.I)


def user_docs() -> set:
    """Labels of documents and files the user added (not part of the shipped library)."""
    return {d["label"] for d in fb.loaded_docs() if os.path.basename(d["file"]) not in fb.DOC_NAMES}


def target_doc(message: str, focus: str | None) -> str | None:
    """The document a message is about: one it names, else the one just added when it says 'this file'."""
    low = message.lower()
    for d in fb.loaded_docs():
        name = d["label"]
        stem = os.path.splitext(os.path.basename(d["file"]))[0].lower()
        if name.lower() in low or (len(stem) >= 4 and re.search(r"\b" + re.escape(stem) + r"\b", low)):
            return name
    if focus and THIS_FILE.search(message):
        return focus
    # names a function, variable or word that only appears in a file the user added (add_reading, ALARM_TEMP…)
    toks = {t.lower() for t in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", message)}
    if toks:
        import answer
        s = answer.store()
        mine = user_docs()
        best, hit = 0, None
        for d in mine:
            words = {w.lower() for m, t in zip(s["metas"], s["texts"]) if m["doc"] == d
                     for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", t)}
            score = sum(2 if "_" in t else 1 for t in toks & words if t not in _COMMON)
            if score > best:
                best, hit = score, d
        if hit and (best >= 2 or hit == focus):
            return hit
    return None


_COMMON = set("what does this that with from have will when where which there their about into your file code "
              "line lines function value values most should could would make many much more some them they".split())


def _is_code_doc(doc: str) -> bool:
    import ingest
    return ingest.is_code(doc)


def doc_task(message: str, doc: str, model: str | None, step) -> dict:
    """Summarise or explain a whole document or code file, with a citation on every sentence."""
    import answer
    s = answer.store()
    rows = sorted(((m["page"], t, m) for m, t in zip(s["metas"], s["texts"]) if m["doc"] == doc), key=lambda r: r[0])
    if not rows:
        return chat(f"I can't find any readable text in **{doc}** yet. If you just added it, give it a few seconds.")
    code = _is_code_doc(doc)
    budget, used, picked = (2600 if code else 1500), 0, []
    stride = max(1, len(rows) // 12) if not code else 1
    for page, text, meta in rows[::stride]:
        words = len(text.split())
        if used + words > budget:
            break
        picked.append({"doc": doc, "page": page, "text": text, "file": meta["file"], "score": 1.0,
                       "region": meta.get("region", "General")})
        used += words
    step(f"Reading {len(picked)} {'blocks of code' if code else 'passages'} from {doc}…")
    context = "\n\n".join(f"Passage {i + 1} {answer.tag(h)}:\n{h['text']}" for i, h in enumerate(picked))
    if code:
        task = ("You are reviewing a source file. Using ONLY the code passages, answer the user's request. "
                "Structure: one sentence on what the file does; then the main functions or parts as a short bulleted list, "
                "each saying what it does; then how they fit together; then any bugs or risks you can see in the code "
                "(only if you really see them). Mention function names in backticks. Each code line starts with its real line "
                "number followed by a colon (for example '24:'); when you mention a line, use exactly that number. End every sentence or bullet with "
                "the tag of the passage it comes from, copied exactly. Under 220 words.")
    else:
        task = ("Using ONLY the passages, answer the user's request about this document. Start with one sentence on what the "
                "document is, then the key points as a short bulleted list. End every sentence or bullet with the tag of "
                "the passage it comes from, copied exactly. Under 180 words.")
    t0 = time.time()
    text = _llm(f"{task}\n\nPassages:\n{context}\n\nUser request: {message}", model, num_predict=600)
    t1 = time.time()
    text = answer._clean_tags(text.strip(), picked)
    if not re.search(r"\[[^\[\]]+, p\.\d+\]", text):
        text = text.rstrip() + " " + answer.tag(picked[0])
    r = {"answer": text, "refused": False, "hits": picked[:5], "best": 1.0, "confidence": "green", "conflict": None,
         "citations": fb.citations(text), "safety": False, "engine": "answer.py",
         "model": model or config.LLM_MODEL, "tokens": 0, "seconds": round(t1 - t0, 2), "gated": False,
         "timing": {"retrieve": 0.0, "generate": round(t1 - t0, 2), "verify": round(time.time() - t1, 2)}}
    return {"kind": "answer", "r": r, "searched": f"{'Explain' if code else 'Summarise'} {doc}", "notes":
            [f"Read {len(picked)} of {len(rows)} {'code blocks' if code else 'passages'} of **{doc}**."], "lang": None}


def is_follow_up(message: str, history: list) -> bool:
    if not history:
        return False
    words = re.findall(r"\w+", message)
    # Only an explicit follow-up cue counts ("and in Antarctica?", "what about it?"). A short message on its own is
    # NOT a follow-up: "is ashu idiot" must never be rewritten into the previous polar question.
    return bool(FOLLOW.match(message)) or (len(words) <= 8 and bool(PRONOUN.search(message)))


def last_question(history: list) -> str | None:
    for turn in reversed(history):
        if turn.get("role") == "user" and turn.get("searched"):
            return turn["searched"]
    return None


def say(text: str, lang: str | None, model: str | None) -> str:
    """A fixed reply in the user's language (falls back to English)."""
    if not lang or lang in EXPERIMENTAL:
        return text
    try:
        return from_english(text, lang, model)
    except Exception:  # noqa: BLE001
        return text


# ---------------------------------------------------------------- the autonomous loop: plan -> act -> observe -> retry
# The agent plans its own sub-tasks, picks a local tool for each, judges what comes back and retries when the
# evidence is weak, then assembles one cited answer. Every guarantee stays: each sub-answer still goes through the
# evidence gate and the citation check, and the loop is bounded (at most 3 sub-tasks, 1 retry each).
COMPOUND = re.compile(r"\?\s+\S|[,;]?\s+\b(and|also|plus|then|as well as)\s+(what|how|can|could|is|are|do|does|should|"
                      r"when|where|who|which|why|must|may)\b", re.I)
MAX_TASKS, MAX_RETRIES = 3, 1


def plan(question: str, model: str | None = None) -> list[str]:
    """Split a compound question into standalone sub-questions (1 to 3). Simple questions stay as one task."""
    if not COMPOUND.search(question) or len(question.split()) < 8:
        return [question]
    parts: list[str] = []
    try:
        out = _llm("Split this question into the separate questions it contains, at most 3. Each must be a complete, "
                   "standalone question that keeps the place and subject from the original. One question per line, "
                   "nothing else.\n\nQuestion: " + question, model, num_predict=120)
        for line in out.splitlines():
            q = re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", line).strip().strip('"')
            if len(q.split()) >= 4:
                parts.append(q if q.endswith("?") else q + "?")
    except Exception:  # noqa: BLE001  the planner is optional: fall back to a plain split
        parts = []
    if not 2 <= len(parts) <= MAX_TASKS:
        m = COMPOUND.search(question)
        a, b = question[:m.start()].strip(" ,;?") + "?", question[m.start():].strip(" ,;?")
        b = re.sub(r"^(and|also|plus|then|as well as)\s+", "", b, flags=re.I) + "?"
        parts = [a, standalone(b, a, model)] if len(a.split()) >= 3 and len(b.split()) >= 2 else [question]
    seen, out_ = set(), []
    for q in parts:
        if q.lower() not in seen:
            seen.add(q.lower())
            out_.append(q)
    return out_[:MAX_TASKS]


def sharpen(question: str, r: dict, model: str | None = None) -> str:
    """Tool: rewrite a question in the formal words a treaty or field manual would use, guided by the closest pages."""
    near = "; ".join(dict.fromkeys(h["doc"] for h in (r.get("hits") or [])[:3]))
    try:
        out = _llm("Rewrite this question for searching treaties, laws and field manuals: use their formal terms "
                   "(e.g. 'mineral resource activities' for mining, 'take or harmful interference' for disturbing "
                   "animals), keep every place name, and keep it one question under 25 words. "
                   + (f"The closest documents were: {near}. " if near else "")
                   + "Reply with the question only.\n\nQuestion: " + question, model, num_predict=60)
        q = out.strip().strip('"').splitlines()[0].strip() if out.strip() else ""
    except Exception:  # noqa: BLE001
        return ""
    return q if len(q.split()) >= 4 and q.lower() != question.lower() else ""


def _on_topic(question: str, hits: list, threshold: float) -> bool:
    """Do the pages a rephrased search found still match the ORIGINAL question as well as the gate requires?
    Stops a retry from drifting to a different question ('Wi-Fi password at Troll' -> 'what is the Svalbard Treaty')."""
    try:
        import numpy as np
        import answer as A
        s = A.store()
        if "_row" not in s:
            s["_row"] = {t: i for i, t in enumerate(s["texts"])}
        rows = [s["_row"][h["text"]] for h in hits[:4] if h.get("text") in s["_row"]]
        if not rows:
            return False
        q = A._embed_query(A.expand(question))
        return float(np.max(s["emb"][rows] @ q)) >= threshold
    except Exception:  # noqa: BLE001  can't check: don't trust the retry
        return False


def _weak(r: dict, threshold: float) -> str:
    """Observe: why this result isn't good enough yet ('' if it is)."""
    best = float(r.get("best") or 0)
    if r.get("refused") and r.get("gated"):
        return "near miss" if best >= threshold - 0.12 else ""
    if r.get("refused"):
        return "pages on topic but no answer"
    if not r.get("citations"):
        return "answer without citations"
    return ""


def run_tasks(question: str, threshold: float | None, model: str | None, safety: bool, only_doc,
              step) -> tuple[dict, list]:
    """Plan, act, observe, retry, combine. Returns (engine result, agent trace)."""
    th = fb.DEFAULT_THRESHOLD if threshold is None else threshold
    trace = []
    t0 = time.time()
    tasks = plan(question) if not only_doc else [question]
    if len(tasks) > 1:
        step(f"Planned {len(tasks)} sub-tasks: " + " · ".join(tasks))
        trace.append(("list-checks", f"Planned {len(tasks)} sub-tasks",
                      "The question asks several things, so I split it and will answer each from the library: "
                      + " ".join(f"({i}) {q}" for i, q in enumerate(tasks, 1)), round(time.time() - t0, 2), "acc"))
    results = []
    for i, q in enumerate(tasks, 1):
        tag = f"Task {i}/{len(tasks)}: " if len(tasks) > 1 else ""
        step(f"{tag}searching {len(fb.loaded_docs())} documents, checking the evidence, writing a cited answer…")
        t1 = time.time()
        r = fb.ask(q, threshold=threshold, model=model, safety=safety, only_doc=only_doc)
        if len(tasks) > 1:
            trace.append(("search", f"{tag}search_library",
                          f"<i>{q}</i> → best match {float(r['best'] or 0):.2f}"
                          + (", refused" if r["refused"] else f", {len(r['citations'])} citations"),
                          round(time.time() - t1, 2), "bad" if r["refused"] else "ok"))
        for _ in range(MAX_RETRIES):
            why = _weak(r, th)
            if not why:
                break
            step(f"{tag}the evidence was weak ({why}), so I'm rephrasing and searching again…")
            t2 = time.time()
            q2 = sharpen(q, r, model)
            if not q2:
                trace.append(("refresh-cw", f"{tag}Observed: {why}", "Couldn't find a better phrasing, kept the result.",
                              None, "bad"))
                break
            r2 = fb.ask(q2, threshold=threshold, model=model, safety=safety, only_doc=only_doc)
            better = ((r["refused"] and not r2["refused"]) or
                      (not r2["refused"] and len(r2["citations"]) > len(r["citations"])))
            drifted = better and not _on_topic(q, r2.get("hits") or [], th)
            better = better and not drifted
            trace.append(("refresh-cw", f"{tag}Observed: {why} → retried",
                          f"Rephrased as <i>{q2}</i> → best match {float(r2['best'] or 0):.2f}"
                          + (", refused" if r2["refused"] else f", {len(r2['citations'])} citations")
                          + (". Kept the new answer." if better else
                             ". Those pages don't match the original question, so the first result stays." if drifted
                             else ". The first result stays."),
                          round(time.time() - t2, 2), "ok" if better else "bad"))
            if better:
                r = r2
        results.append((q, r))

    if len(results) == 1:
        return results[0][1], trace
    good = [(q, r) for q, r in results if not r["refused"]]
    if not good:
        return results[0][1], trace
    parts, hits, seen = [], [], set()
    for q, r in results:
        parts.append(f"**{q}**\n\n" + (r["answer"].replace(fb.SAFETY_LINE, "").strip() if not r["refused"]
                                        else "Not in the library: none of the documents answers this part."))
        for h in r["hits"]:
            k = (h["doc"], h["page"], h["text"][:60])
            if k not in seen:
                seen.add(k)
                hits.append(h)
    answer = "\n\n".join(parts)
    if any(fb.SAFETY_LINE in r["answer"] for _, r in good):
        answer += "\n\n" + fb.SAFETY_LINE
    base = good[0][1]
    merged = dict(base, answer=answer, refused=False, gated=False, hits=hits,
                  best=max(float(r["best"] or 0) for _, r in good),
                  citations=fb.citations(answer), conflict=next((r["conflict"] for _, r in good if r["conflict"]), None),
                  tokens=sum(int(r.get("tokens") or 0) for _, r in results),
                  timing={k: round(sum(float((r.get("timing") or {}).get(k) or 0) for _, r in results), 2)
                          for k in ("retrieve", "generate", "verify")})
    trace.append(("layers", "Combined the results",
                  f"{len(good)} of {len(results)} sub-tasks answered; {len(merged['citations'])} citations kept, "
                  "each still tied to a page that was retrieved.", None, "ok"))
    return merged, trace


def web_turn(question: str, model: str | None, step, reply_lang: str | None, fallback: dict) -> dict:
    """Online: answer from the web, clearly labelled. Offline or on any failure: the offline reply (fallback)."""
    try:
        import web
        if not (WEB_ON and web.online()):
            return fallback
        step("Online: the library doesn't cover this, so I'm searching the web…")
        w = web.answer(question, _llm, model)
    except Exception:  # noqa: BLE001
        return fallback
    if not w or w["refused"]:
        return fallback if not w else dict(fallback, text=fallback.get("text", "") +
                                           "\n\n*I also searched the web (online) and found nothing clear.*")
    out = {"kind": "web", "searched": question, "web": w, "text": w["answer"], "lang": None, "notes": []}
    if reply_lang in EXPERIMENTAL:
        out["notes"].append(LANG_NOTE.format(lang=reply_lang))
    if reply_lang and reply_lang not in EXPERIMENTAL:
        try:
            out["translated"] = from_english(w["answer"].replace("[W", "[Web, p."), reply_lang, model).replace("[Web, p.", "[W")
            out["lang"] = reply_lang
        except Exception:  # noqa: BLE001
            pass
    return out


WEB_ON = True          # the sidebar toggle sets this


def respond(message: str, history: list | None = None, threshold: float | None = None,
            model: str | None = None, safety: bool = True, on_step=None, answer_lang: str | None = None,
            focus: str | None = None) -> dict:
    """One chat turn. history: earlier turns, each {"role": "user"|"assistant", "searched": str, ...}.
    on_step(text) is called as the agent moves on, so the UI can show live progress."""
    history = history or []
    step = on_step or (lambda _text: None)
    msg = " ".join((message or "").split())
    if not msg:
        return chat("Type a question in the box below, or tap one of the examples.")
    if not re.search(r"[A-Za-zÀ-ÿऀ-ॿ஀-௿ఀ-౿Ѐ-ӿ]{2,}|[一-鿿]{2,}", msg):
        return chat("I didn't catch a question there. Try something like: *" + EXAMPLES[1] + "*")
    if GREETING.match(msg):
        return chat("Hello! " + help_text())
    if THANKS.match(msg):
        return chat("Glad to help. Ask another question whenever you need one; I work with the Wi-Fi off.")
    if LIBRARY.search(msg):
        return chat(library_text())
    if BYE.match(msg):
        return chat("Bye for now! Everything stays on this laptop, so I'll be here, with or without Wi-Fi.")
    if HOWRU.match(msg):
        return chat("I'm running well, thanks: the model is loaded and the library is indexed. What do you need to "
                    "know? " + "For example: *" + EXAMPLES[2] + "*")
    if OFFLINE_Q.search(msg) and len(msg.split()) <= 14:
        import config as _c
        return chat(f"I run **entirely on this laptop**: the language model (*{_c.LLM_MODEL}*), the search index and your "
                    "files never leave it, and no internet is needed to answer. The only time I go online is the optional "
                    "check for newer versions of the source PDFs, and only when a connection happens to be there. "
                    "Fieldbook was built by the Mandem Programmers team for HackNorth 2026.")
    if HELP.search(msg) and len(msg.split()) <= 12:
        return chat(help_text())

    notes = []
    lang = language_of(msg)
    english = msg
    reply_lang = answer_lang if answer_lang and answer_lang != "English" else (None if answer_lang == "English" else lang)
    if lang:
        step(f"Translating your {lang} question on the local model…")
        english = to_english(msg, lang, model)
        notes.append(f"Translated from {lang}: *{english}*. "
                     + ("The small offline model can't write reliable " + lang + ", so the answer is in English. "
                        if lang in EXPERIMENTAL else "")
                     + "If that's not what you meant, ask in English.")

    if len(english) > MAX_CHARS:
        english = english[:MAX_CHARS].rsplit(" ", 1)[0]
        notes.append("Your message was long, so I searched with its first part.")

    doc = target_doc(english, focus)
    if doc and (FILE_TASK.search(english) or english.strip().lower() in (doc.lower(), f"{doc.lower()}?")):
        return doc_task(english, doc, model, step)
    if VAGUE.match(english) and not last_question(history):
        return {"kind": "chat", "searched": None, "suggest": EXAMPLES[:4] if not focus else
                [f"Summarise {focus}", f"What are the key points of {focus}?"] + EXAMPLES[:2],
                "text": "Happy to help, but I need a little more to go on. What is it about: a place (Svalbard or "
                        "Antarctica), a task (permits, samples, travel), a danger (frostbite, polar bears, crevasses), "
                        "the generator" + (f", or the file you added (**{focus}**)" if focus else "") + "?"}

    asked = english          # as the person wrote it (in English): the web gets this, not the library-spelling fix
    codey = bool(doc and _is_code_doc(doc)) or bool(re.search(r"\w[_.(]\w|\(\)|[{};]", english))
    fixed = None if codey else fb.did_you_mean(english)
    if fixed:
        changes = [f"{a} → {b}" for a, b in zip(english.split(), fixed.split()) if a != b]
        notes.append("Spelling fixed: " + ", ".join(changes[:4]))
        english = fixed

    topic = None
    if not doc and not codey and len(re.findall(r"[A-Za-z]+", english)) <= 2 and not english.rstrip().endswith("?"):
        topic = english.strip(" .!")
        english = f"What are the key rules and safety steps for {topic}?"
        notes.append(f"Short topic, read as: *{english}*")

    searched = english
    prev = last_question(history)
    follow = bool(prev) and is_follow_up(english, history)
    if OFFENSIVE.search(english) or (not follow and not doc and not on_topic(topic or english, model)):
        step("Checking whether the library covers this…")
        no = POLITE_NO if not user_docs() else POLITE_NO.replace("the camp generator.", "the camp generator, plus the files you added.")
        off = {"kind": "chat", "searched": None, "offtopic": True, "text": say(no, reply_lang, model),
               "suggest": EXAMPLES[:3]}
        return off if OFFENSIVE.search(english) else web_turn(asked, model, step, reply_lang, off)
    if follow:
        step("Follow-up detected: rewriting it with the earlier question…")
        searched = standalone(english, prev, model)
        notes.append(f"Follow-up, read as: *{searched}*")

    key = (searched.lower(), threshold, model, safety, doc)
    if key in _CACHE:
        r = dict(_CACHE[key], seconds=0.0, cached=True)
    else:
        t0 = time.time()
        r, trace = run_tasks(searched, threshold, model, safety, doc if doc in user_docs() else None, step)
        r = dict(r, agent_trace=trace)
        r["seconds"] = round(time.time() - t0, 2)
        _CACHE[key] = r

    if topic and r["refused"]:      # a bare topic the library can't summarise: offer sharper questions
        return {"kind": "chat", "searched": searched, "suggest": suggestions(topic) if known(topic) else EXAMPLES[:4],
                "text": (f"I couldn't find a clear answer for just *{topic}*. What would you like to know about it?"
                         if known(topic) else
                         f"I didn't recognise *{topic}*. Try asking a full question, or tap one of these:")}
    polar = re.search(r"\b(antarctic\w*|arctic|svalbard|spitsbergen|longyearbyen|polar|glacier\w*|treaty|protocol|"
                      r"expedition\w*|generator|honda|penguin\w*|bear\w*|ice|crevasse\w*|frostbite|hypotherm\w*|field)\b",
                      searched, re.I) or doc
    if r["refused"] and not polar:          # e.g. "what's the weather in Delhi": not a library question at all
        r = dict(r, gated=True)
    if r["refused"] and r.get("gated"):    # nothing in the library is close: a polite, specific no, without sources
        return web_turn(asked if not follow else searched, model, step, reply_lang, {"kind": "chat", "searched": searched, "offtopic": True, "suggest": EXAMPLES[:3],
                "text": say("Sorry, I couldn't find that in the library, so I won't guess. I only answer from the "
                            "documents and files on this laptop. Try asking about Antarctic or Svalbard rules, permits, "
                            "field safety or the generator" + (", or about a file you added." if user_docs() else "."),
                            reply_lang, model)})
    out = {"kind": "answer", "r": r, "searched": searched, "notes": notes, "lang": lang}
    if reply_lang in EXPERIMENTAL and not r["refused"] and lang != reply_lang:
        notes.append(LANG_NOTE.format(lang=reply_lang))
    if reply_lang and not r["refused"] and reply_lang not in EXPERIMENTAL:
        try:
            step(f"Writing the answer in {reply_lang}…")
            out["translated"] = from_english(r["answer"], reply_lang, model)
            out["lang"] = reply_lang
        except Exception:  # noqa: BLE001  keep the English answer if translation fails
            notes.append(f"I couldn't write this answer in {reply_lang} cleanly with the small offline model, "
                         "so here it is in English.")
    return out


def clear_cache() -> None:
    global _WORDS
    _CACHE.clear()
    _WORDS = None          # the library changed, so rebuild the word list


def questions_for(doc: str, n: int = 4, model: str | None = None) -> list[dict]:
    """Suggested questions written from a newly added document, one per passage, each with its page.
    Returns [{"q": question, "page": N}], best effort (empty list if the model is unavailable)."""
    import answer
    s = answer.store()
    rows = [(m["page"], t) for m, t in zip(s["metas"], s["texts"]) if m["doc"] == doc and len(t.split()) > 80]
    if not rows:
        return []
    rows.sort(key=lambda r: r[0])
    step = max(1, len(rows) // (n + 1))
    picks = [rows[min(len(rows) - 1, step * (i + 1))] for i in range(n)]
    out, seen = [], set()
    for page, text in picks:
        try:
            q = _llm("Here is a passage from the document '" + doc + "':\n\n" + " ".join(text.split()[:260]) +
                     "\n\nWrite ONE short, specific question (under 16 words) that a field team member might ask "
                     "and that this passage answers. Reply with the question only.", model, num_predict=40)
        except Exception:  # noqa: BLE001
            break
        q = q.strip().strip('"').splitlines()[0].strip() if q.strip() else ""
        if q and not q.endswith("?"):
            q += "?"
        if 3 <= len(q.split()) <= 25 and q.lower() not in seen:
            seen.add(q.lower())
            out.append({"q": q, "page": page})
    return out
