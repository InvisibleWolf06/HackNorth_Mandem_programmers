"""Offline voice (tonight's bonus).  Owner: Akhil SB (C).
Speech in: faster-whisper tiny.en.  Speech out: Piper en_US-lessac-medium (download once, see guide).
"""
import io
import wave
from pathlib import Path

_stt = None
_tts = None
VOICE = Path(__file__).parent / "voices" / "en_US-lessac-medium.onnx"


def transcribe(wav_bytes: bytes) -> str:
    global _stt
    from faster_whisper import WhisperModel
    if _stt is None:
        _stt = WhisperModel("tiny.en", device="cpu", compute_type="int8")
    segments, _ = _stt.transcribe(io.BytesIO(wav_bytes), language="en")
    return " ".join(s.text.strip() for s in segments)


def speak(text: str) -> bytes:
    global _tts
    from piper_tts import PiperVoice
    if _tts is None:
        _tts = PiperVoice.load(str(VOICE))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        _tts.synthesize_wav(text, wav)
    return buf.getvalue()
