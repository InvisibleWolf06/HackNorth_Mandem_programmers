"""sourcesync.py: when the laptop has a connection, check each document's source link and pull in updates.

Fieldbook always answers from the local copies in library/. When a link appears, this checks every
source listed in sources.json, downloads any PDF that is new or has changed, keeps the old copy in
library/_previous/, and re-indexes only that file. Then it goes back to working offline.

Run by hand:  python sourcesync.py        (the app also runs it by itself when it sees a connection)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY = os.path.join(HERE, "library")
MANIFEST = os.path.join(HERE, "sources.json")
STATE = os.path.join(HERE, "index", "sync_state.json")
HEADERS = {"User-Agent": "Fieldbook/1.0 (offline document library; checks for updated PDFs)"}
EVERY = 30 * 60          # check the links at most every 30 minutes


def online(timeout: float = 2.0) -> bool:
    try:
        socket.create_connection(("1.1.1.1", 53), timeout=timeout).close()
        return True
    except OSError:
        return False


def _load(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path: str, data) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _sha(path: str) -> str | None:
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sources() -> list[dict]:
    """[{file, url}] from sources.json; entries without a url are kept so the UI can list them."""
    return _load(MANIFEST, {"sources": []}).get("sources", [])


def state() -> dict:
    return _load(STATE, {})


def due() -> bool:
    return time.time() - state().get("checked_at", 0) > EVERY


def check(force: bool = False, on_step=None) -> dict:
    """Checks every link. Returns {"online", "checked", "updated": [file], "added": [file], "failed": [(file, why)]}."""
    step = on_step or (lambda _t: None)
    out = {"online": online(), "checked": 0, "updated": [], "added": [], "failed": [], "skipped": 0}
    if not out["online"]:
        return out
    st = state()
    if not force and time.time() - st.get("checked_at", 0) < EVERY:
        out["skipped"] = 1
        return out
    seen = st.setdefault("files", {})
    changed = []
    for src in sources():
        name, url = src.get("file"), src.get("url")
        if not name or not url:
            continue
        step(f"Checking {name}…")
        path = os.path.join(LIBRARY, name)
        meta = seen.get(name, {})
        try:
            head = requests.head(url, headers=HEADERS, timeout=8, allow_redirects=True)
            tag = head.headers.get("ETag") or head.headers.get("Last-Modified") or head.headers.get("Content-Length")
            out["checked"] += 1
            if os.path.exists(path) and tag and tag == meta.get("tag"):
                continue                                   # unchanged since the last check
            step(f"Downloading {name}…")
            r = requests.get(url, headers=HEADERS, timeout=60)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                raise ValueError("the link did not return a PDF")
            new_sha = hashlib.sha256(r.content).hexdigest()
            old_sha = _sha(path)
            meta.update(tag=tag, sha=new_sha, url=url, at=time.time())
            seen[name] = meta
            if new_sha == old_sha:
                continue                                   # same bytes, only the headers were new
            if old_sha:
                os.makedirs(os.path.join(LIBRARY, "_previous"), exist_ok=True)
                shutil.copy2(path, os.path.join(LIBRARY, "_previous", f"{time.strftime('%Y%m%d')}_{name}"))
                out["updated"].append(name)
            else:
                out["added"].append(name)
            with open(path, "wb") as f:
                f.write(r.content)
            changed.append(name)
        except Exception as e:  # noqa: BLE001  one bad link must not stop the rest
            out["failed"].append((name, str(e)[:120]))
    st["checked_at"] = time.time()
    _save(STATE, st)
    if changed:
        step("Re-indexing the changed documents…")
        import app_backend as fb
        fb.sync_library(changed)
    return out


if __name__ == "__main__":
    res = check(force=True, on_step=print)
    print(json.dumps(res, indent=2))


# ---------------------------------------------------------------- background run for the app
import threading  # noqa: E402

JOB = {"running": False, "step": "", "result": None, "reported": True}
_LOCK = threading.Lock()


def start_background(force: bool = False) -> bool:
    """Runs check() in a thread so the app stays usable. Returns False if a check is already running."""
    with _LOCK:
        if JOB["running"]:
            return False
        JOB.update(running=True, step="Connection found: checking source links…", result=None)

    def run():
        try:
            res = check(force=force, on_step=lambda t: JOB.update(step=t))
        except Exception as e:  # noqa: BLE001
            res = {"online": True, "checked": 0, "updated": [], "added": [], "failed": [("sync", str(e)[:120])]}
        JOB.update(running=False, step="", result=res, reported=False)
    threading.Thread(target=run, daemon=True, name="fieldbook-sync").start()
    return True
