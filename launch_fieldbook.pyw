"""Fieldbook launcher: double-click (or use the desktop shortcut) to open Fieldbook in its own window.

Runs with the project's .venv pythonw.exe, so no console window appears. Starts the Streamlit server
hidden if it isn't already running on port 8501, waits until it answers, then opens it in Edge's
app mode (a clean window with no tabs or address bar). Falls back to Chrome, then the default browser.
"""
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = 8501
URL = f"http://localhost:{PORT}"
LOG = HERE / "launcher.log"
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def log(msg: str) -> None:
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def port_open() -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def server_ready() -> bool:
    try:
        with urllib.request.urlopen(URL + "/_stcore/health", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def python_exe() -> str:
    for name in ("python.exe", "pythonw.exe"):
        p = HERE / ".venv" / "Scripts" / name
        if p.exists():
            return str(p)
    return sys.executable


def start_server() -> None:
    env = dict(os.environ)
    if not (HERE / "answer.py").exists():      # teammates without the retrieval code still get a working app
        env["FIELDBOOK_FAKE"] = "1"
        log("answer.py not found: starting in Test mode (FIELDBOOK_FAKE=1)")
    out = open(HERE / "launcher.log", "a", encoding="utf-8")
    subprocess.Popen([python_exe(), "-m", "streamlit", "run", "app.py", "--server.port", str(PORT),
                      "--server.headless", "true"], cwd=HERE, env=env, stdout=out, stderr=out,
                     creationflags=NO_WINDOW)
    log("started streamlit")


def browser() -> list | None:
    cands = [shutil.which("msedge"),
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
             shutil.which("chrome"),
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
             os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")]
    for c in cands:
        if c and os.path.exists(c):
            return [c, f"--app={URL}", "--window-size=1440,900"]
    return None


def main() -> None:
    if not port_open():
        start_server()
        for _ in range(120):                    # up to a minute for the first start
            if server_ready():
                break
            time.sleep(0.5)
        else:
            log("server did not answer in time")
    cmd = browser()
    if cmd:
        subprocess.Popen(cmd, creationflags=NO_WINDOW)
    else:
        webbrowser.open(URL)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"launcher failed: {e!r}")
