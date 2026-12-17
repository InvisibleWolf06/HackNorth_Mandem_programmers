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

import re
import time

import app_backend as fb

MAX_CHARS = 600            # longer messages are cut for the search; the user is told
_CACHE: dict = {}

GREETING = re.compile(r"^\s*(hi+|hello+|hey+|hiya|yo|good (morning|afternoon|evening)|namaste|vanakkam)\b[\s!.?]*$", re.I)
THANKS = re.compile(r"^\s*(thanks?|thank you|thx|ty|ok(ay)?|cool|great|nice|perfect|got it)\b[\s!.?]*$", re.I)
HELP = re.compile(r"\b(what can you do|help|how (do|does) (this|it|fieldbook) work|who are you|what are you)\b", re.I)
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
    return ("I'm **Fieldbook**, an offline librarian for polar field teams. Ask me about Antarctic and Svalbard "
            "rules, permits, field safety or the camp generator. I answer **only from the PDFs in the library**, "
            "cite the page for every sentence, and say *Not in the library* rather than guess.\n\n"
            "Try: *" + EXAMPLES[0] + "* You can also ask follow-ups like *and what about Antarctica?*, "
            "speak your question with the mic, or ask in Hindi or Tamil.")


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
    best = answer.evidence(answer.retrieve(question))
    if best >= 0.78 and not SMALLTALK.search(question):
        return True
    try:
        verdict = _llm("A librarian holds only these documents: the Antarctic Treaty, the Madrid Protocol, the Svalbard "
                       "Treaty and Svalbard environmental law, polar field-safety manuals, visitor guidelines, polar bear "
                       "and firearm guidance, and a Honda generator manual.\nQuestion: " + question +
                       "\nCould these documents answer it? Reply with one word: yes or no.", model, num_predict=3)
    except Exception:  # noqa: BLE001  model down: let the evidence gate decide
        return True
    return verdict.strip().lower().startswith("y")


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


def respond(message: str, history: list | None = None, threshold: float | None = None,
            model: str | None = None, safety: bool = True, on_step=None, answer_lang: str | None = None) -> dict:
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
    if HELP.search(msg) and len(msg.split()) <= 8:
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

    fixed = fb.did_you_mean(english)
    if fixed:
        changes = [f"{a} → {b}" for a, b in zip(english.split(), fixed.split()) if a != b]
        notes.append("Spelling fixed: " + ", ".join(changes[:4]))
        english = fixed

    topic = None
    if len(re.findall(r"[A-Za-z]+", english)) <= 2 and not english.rstrip().endswith("?"):
        topic = english.strip(" .!")
        english = f"What are the key rules and safety steps for {topic}?"
        notes.append(f"Short topic, read as: *{english}*")

    searched = english
    prev = last_question(history)
    follow = bool(prev) and is_follow_up(english, history)
    if OFFENSIVE.search(english) or (not follow and not on_topic(topic or english, model)):
        step("Checking whether the library covers this…")
        return {"kind": "chat", "searched": None, "offtopic": True, "text": say(POLITE_NO, reply_lang, model),
                "suggest": EXAMPLES[:3]}
    if follow:
        step("Follow-up detected: rewriting it with the earlier question…")
        searched = standalone(english, prev, model)
        notes.append(f"Follow-up, read as: *{searched}*")

    key = (searched.lower(), threshold, model, safety)
    if key in _CACHE:
        r = dict(_CACHE[key], seconds=0.0, cached=True)
    else:
        step(f"Searching {len(fb.loaded_docs())} documents, checking the evidence, writing a cited answer…")
        t0 = time.time()
        r = fb.ask(searched, threshold=threshold, model=model, safety=safety)
        r["seconds"] = round(time.time() - t0, 2)
        _CACHE[key] = r

    if topic and r["refused"]:      # a bare topic the library can't summarise: offer sharper questions
        return {"kind": "chat", "searched": searched, "suggest": suggestions(topic) if known(topic) else EXAMPLES[:4],
                "text": (f"I couldn't find a clear answer for just *{topic}*. What would you like to know about it?"
                         if known(topic) else
                         f"I didn't recognise *{topic}*. Try asking a full question, or tap one of these:")}
    if r["refused"] and r.get("gated"):    # nothing in the library is close: a polite, specific no, without sources
        return {"kind": "chat", "searched": searched, "offtopic": True, "suggest": EXAMPLES[:3],
                "text": "Sorry, I couldn't find that in the library, so I won't guess. I only answer from the polar "
                        "documents on this laptop. Try asking about Antarctic or Svalbard rules, permits, field safety "
                        "or the generator."}
    out = {"kind": "answer", "r": r, "searched": searched, "notes": notes, "lang": lang}
    if reply_lang in EXPERIMENTAL and not r["refused"] and lang != reply_lang:
        notes.append(f"Answers in {reply_lang} need the optional multilingual model (not installed yet), "
                     "so here it is in English.")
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
