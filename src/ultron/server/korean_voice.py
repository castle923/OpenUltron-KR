"""Windows Korean voice I/O. Audio stays in memory during normal use."""

import io
import wave
from functools import lru_cache

import pythoncom
import sounddevice as sd
from win32com.client import Dispatch


@lru_cache(maxsize=1)
def recognizer():
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=4,
                        download_root=".runtime/whisper", local_files_only=True)


def transcribe(audio):
    segments, _ = recognizer().transcribe(
        audio, language="ko", beam_size=3, vad_filter=True,
        hotwords="울트론 GPU 메모리 VRAM",
    )
    return " ".join(s.text.strip() for s in segments).strip()


def listen(stop, on_recorded):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        with sd.RawInputStream(samplerate=16000, channels=1, dtype="int16") as mic:
            for _ in range(120):  # 12 seconds maximum
                if stop.is_set():
                    break
                chunk, overflow = mic.read(1600)
                if overflow:
                    raise RuntimeError("마이크 입력이 끊겼습니다.")
                wav.writeframesraw(bytes(chunk))
        if wav.getnframes() < 4800:
            return ""
    on_recorded()
    audio.seek(0)
    return transcribe(audio)


def speak(text, wav_path=None):
    pythoncom.CoInitialize()
    stream = None
    try:
        voice = Dispatch("SAPI.SpVoice")
        voice.Voice = next(v for v in voice.GetVoices() if "Heami" in v.GetDescription())
        if wav_path:
            stream = Dispatch("SAPI.SpFileStream")
            stream.Open(str(wav_path), 3)
            voice.AudioOutputStream = stream
        voice.Speak(text, 16)  # Plain text only, never interpret model output as XML.
    finally:
        if stream is not None:
            stream.Close()
        pythoncom.CoUninitialize()
