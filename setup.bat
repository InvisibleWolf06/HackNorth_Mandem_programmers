@echo off
REM One-time setup on Windows. Needs internet. Run from the fieldbook folder.
py -3.11 -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
ollama pull qwen2.5:3b
ollama pull nomic-embed-text
python -m piper_tts.download_voices en_US-lessac-medium --data-dir voices
echo Setup done. Next: put the PDFs in library\ and run  python ingest.py
