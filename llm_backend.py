"""Picks the model backend.
Real Ollama by default. On a laptop without Ollama, set FIELDBOOK_FAKE=1 to use a stand-in
(word-overlap embeddings + a canned answer) so you can test the code and the UI.
Windows:  set FIELDBOOK_FAKE=1      PowerShell:  $env:FIELDBOOK_FAKE="1"
"""
import os

if os.environ.get("FIELDBOOK_FAKE") == "1":
    import fake_ollama as ollama  # noqa: F401
else:
    import ollama  # noqa: F401
