"""Windows Korean voice I/O. Audio stays in memory during normal use."""

import re
import sys
from collections import deque
from functools import lru_cache
from pathlib import Path

import numpy as np
import pythoncom
import sounddevice as sd
from win32com.client import Dispatch

from ultron.server.korean_config import OPTIONS


def model_path():
    base = (
        Path(sys.executable).parent / "models" / "whisper-small"
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[3]
        / ".runtime"
        / "whisper"
        / "models--Systran--faster-whisper-small"
        / "snapshots"
    )
    for folder in [base, *base.glob("*")]:
        if all(
            (folder / k).is_file()
            for k in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")
        ):
            return folder
    return None


@lru_cache(maxsize=1)
def recognizer():
    from faster_whisper import WhisperModel

    path = model_path()
    if not path:
        raise FileNotFoundError("Whisper small")
    return WhisperModel(
        str(path),
        device="cpu",
        compute_type="int8",
        cpu_threads=4,
        local_files_only=True,
    )


def transcribe(audio):
    segments, _ = recognizer().transcribe(
        audio,
        language="ko",
        beam_size=5,
        vad_filter=True,
        hotwords="울트론 GPU 메모리 VRAM 계산기 메모장 실행해 줘 켜 줘 취소",
    )
    return " ".join(s.text.strip() for s in segments).strip()


def capture(
    stop, *, automatic=False, follow=False, on_voice=None, seconds=12, patience=50
):
    audio = bytearray()
    if not stop.is_set():
        with sd.RawInputStream(
            device=None if OPTIONS["mic"] == -1 else OPTIONS["mic"],
            samplerate=16000,
            channels=1,
            dtype="int16",
        ) as mic:
            lead = deque(maxlen=4)
            silence = 0
            waiting = automatic
            waited = 0
            while not stop.is_set() and len(audio) < seconds * 32000:
                chunk, overflow = mic.read(1600)
                if overflow:
                    raise RuntimeError("마이크 입력이 끊겼습니다.")
                if automatic:
                    loud = np.abs(np.frombuffer(chunk, dtype=np.int16)).mean() > 180
                    if waiting:
                        waited += 1
                        if not loud:
                            if follow and waited >= patience:
                                return None
                            lead.append(bytes(chunk))
                            continue
                        waiting = False
                        if on_voice:
                            on_voice()
                        audio.extend(b"".join(lead))
                    silence = 0 if loud else silence + 1
                audio.extend(chunk)
                if silence >= 7:
                    break
    if len(audio) < 9600:
        return None
    return np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768.0


def listen(
    stop,
    on_recorded,
    *,
    automatic=False,
    follow=False,
    on_voice=None,
    cancel=None,
    on_audio=None,
    patience=50,
):
    audio = capture(
        stop, automatic=automatic, follow=follow, on_voice=on_voice, patience=patience
    )
    if audio is None or (automatic and stop.is_set()) or (cancel and cancel.is_set()):
        return ""
    on_recorded()
    if on_audio:
        on_audio(audio)
    return transcribe(audio)


def wake_question(
    stop, notify, *, approving=False, verify=None, follow=False, patience=50
):
    """Only a leading invocation may enter the conversation.

    follow=True is the opt-in continuous mode: one utterance without the wake
    word is accepted for patience/10 seconds. It is verified like any other.
    """
    while not stop.is_set():
        clip = []
        notify("follow" if follow else "idle")
        text = listen(
            stop,
            lambda: notify("recorded"),
            automatic=True,
            follow=follow,
            on_voice=lambda: notify("hearing"),
            on_audio=clip.append,
            patience=patience,
        )
        patience = 50
        if stop.is_set():
            break
        match = re.match(r"^울\s*트\s*론(?:[\s,.!?…]+|$)", text)
        if not follow and not match:
            continue
        if text and verify:
            verify(clip.pop() if clip else None)
        question = (text[match.end() :] if match else text).strip()
        follow = bool(match and not question)
        if question and (
            approving or question.strip(" .!?") not in {"취소", "그만", "하지 마"}
        ):
            return question
    return ""


def speak(text, wav_path=None, *, cancel=None):
    pythoncom.CoInitialize()
    stream = None
    try:
        voice = Dispatch("SAPI.SpVoice")
        voice.Voice = next(
            v for v in voice.GetVoices() if "Heami" in v.GetDescription()
        )
        voice.Rate = OPTIONS["rate"]
        voice.Volume = OPTIONS["volume"]
        if wav_path:
            stream = Dispatch("SAPI.SpFileStream")
            stream.Open(str(wav_path), 3)
            voice.AudioOutputStream = stream
        if cancel is None:
            voice.Speak(text, 16)  # Plain text, not XML.
        elif not cancel.is_set():
            voice.Speak(text, 17)  # Plain text, asynchronous.
            while not voice.WaitUntilDone(50):
                if cancel.is_set():
                    voice.Speak("", 3)  # Purge queued speech on shutdown.
                    break
    finally:
        if stream is not None:
            stream.Close()
        pythoncom.CoUninitialize()
