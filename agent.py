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
SCRIPTS = {"Hindi": r"[ऀ-ॿ]", "Tamil": r"[஀-௿]", "Norwegian": r"[æøåÆØÅ]"}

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
    return None


def _llm(prompt: str, model: str | None) -> str:
    import config
    from llm_backend import ollama
    r = ollama.chat(model=model or config.LLM_MODEL, options={"temperature": 0},
                    messages=[{"role": "user", "content": prompt}])
    return r["message"]["content"].strip()


def to_english(text: str, lang: str, model: str | None) -> str:
    return _llm(f"Translate this {lang} question into English. Reply with the English question only.\n\n{text}", model)


def from_english(text: str, lang: str, model: str | None) -> str:
    """Translate the answer; citation tags are swapped for [1], [2]… first so they come back unchanged."""
    tags = []

    def hold(m):
        tags.append(m.group(0))
        return f"[{len(tags)}]"
    plain = re.sub(r"\[[^\[\]]+?, p\.\d+\]", hold, text)
    out = _llm(f"Translate into {lang}. Keep the markers [1], [2] and so on exactly where they are. "
               f"Reply with the translation only.\n\n{plain}", model)
    return re.sub(r"\[(\d+)\]", lambda m: tags[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(tags) else "", out)


def is_follow_up(message: str, history: list) -> bool:
    if not history:
        return False
    words = re.findall(r"\w+", message)
    return bool(FOLLOW.match(message)) or (len(words) <= 6 and bool(PRONOUN.search(message))) or len(words) <= 3


def last_question(history: list) -> str | None:
    for turn in reversed(history):
        if turn.get("role") == "user" and turn.get("searched"):
            return turn["searched"]
    return None


def respond(message: str, history: list | None = None, threshold: float | None = None,
            model: str | None = None, safety: bool = True) -> dict:
    """One chat turn. history: earlier turns, each {"role": "user"|"assistant", "searched": str, ...}."""
    history = history or []
    msg = " ".join((message or "").split())
    if not msg:
        return chat("Type a question in the box below, or tap one of the examples.")
    if not re.search(r"[A-Za-zऀ-ॿ஀-௿]{2,}", msg):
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
    if lang:
        english = to_english(msg, lang, model)
        notes.append(f"Translated from {lang}: *{english}*")

    if len(english) > MAX_CHARS:
        english = english[:MAX_CHARS].rsplit(" ", 1)[0]
        notes.append("Your message was long, so I searched with its first part.")

    fixed = fb.did_you_mean(english)
    if fixed:
        changes = [f"{a} → {b}" for a, b in zip(english.split(), fixed.split()) if a != b]
        notes.append("Spelling fixed: " + ", ".join(changes[:4]))
        english = fixed

    if len(re.findall(r"[A-Za-z]+", english)) <= 2 and not english.rstrip().endswith("?"):
        english = f"What does the library say about {english.strip(' .!')}? Give the key rules or steps."
        notes.append("Short topic: I looked up the key rules and steps.")

    searched = english
    prev = last_question(history)
    if prev and is_follow_up(english, history):
        searched = f"{english} (follow-up to the earlier question: {prev})"
        notes.append(f"Follow-up to: *{prev}*")

    key = (searched.lower(), threshold, model, safety)
    if key in _CACHE:
        r = dict(_CACHE[key], seconds=0.0, cached=True)
    else:
        t0 = time.time()
        r = fb.ask(searched, threshold=threshold, model=model, safety=safety)
        r["seconds"] = round(time.time() - t0, 2)
        _CACHE[key] = r

    out = {"kind": "answer", "r": r, "searched": searched, "notes": notes, "lang": lang}
    if lang and not r["refused"]:
        try:
            out["translated"] = from_english(r["answer"], lang, model)
        except Exception:  # noqa: BLE001  keep the English answer if translation fails
            pass
    return out


def clear_cache() -> None:
    _CACHE.clear()
