"""Local microphone transcription (faster-whisper) and speech (pyttsx3)."""
from __future__ import annotations

def listen_once(seconds=6, model_size="base"):
    try:
        import sounddevice as sd
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError("Install voice dependencies: pip install sounddevice faster-whisper") from exc
    sample_rate = 16000
    audio = sd.rec(int(seconds * sample_rate), samplerate=sample_rate, channels=1, dtype="float32")
    sd.wait()
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments, _ = model.transcribe(np.squeeze(audio), vad_filter=True)
    return " ".join(segment.text.strip() for segment in segments).strip()

def speak(text):
    import pyttsx3
    engine = pyttsx3.init()
    engine.setProperty("rate", 180)
    engine.say(text)
    engine.runAndWait()
    engine.stop()
