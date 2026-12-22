"""Local, per-Windows-user verification for the Korean HUD."""

import hashlib
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import win32crypt

from ultron import voice_id

LINES = (
    "오늘은 맑은 하늘 아래에서 천천히 산책하고 싶습니다.",
    "울트론, 내일 아침 일곱 시에 일어나서 책을 읽겠습니다.",
    "지금 사용하는 컴퓨터의 메모리와 그래픽 카드 상태를 알려 주세요.",
)
TEST_LINE = "창문을 열고 아침 공기를 마시며 하루를 시작합니다."
THRESHOLD = 0.65  # Provisional. Not calibrated on this user's voice.
if getattr(sys, "frozen", False):
    voice_id.MODEL = Path(sys.executable).parent / "models" / voice_id.MODEL.name
PROFILE = Path(os.environ["LOCALAPPDATA"]) / "OpenUltron-KR" / "speaker.dpapi"


class Rejected(Exception):
    """Safe, non-identifying reason to show on the local HUD."""


@lru_cache(maxsize=1)
def check_model():
    if (
        not voice_id.MODEL.is_file()
        or hashlib.sha256(voice_id.MODEL.read_bytes()).hexdigest() != voice_id.SHA256
    ):
        raise Rejected("화자 모델이 없거나 손상됐습니다. 설치 안내를 확인하세요.")


def embedding(audio, *, enrolling=False):
    from faster_whisper.vad import get_speech_timestamps

    sr = voice_id.SR
    minimum = 2.0 if enrolling else voice_id.MIN_SECONDS
    if audio is None or audio.ndim != 1 or len(audio) < minimum * sr:
        raise Rejected("음성이 짧습니다. 한 문장으로 길게 말씀하세요.")
    if not np.isfinite(audio).all() or np.mean(np.abs(audio) >= 0.995) > 0.01:
        raise Rejected("입력이 깨집니다. 마이크와 거리를 조절하세요.")
    frames = audio[: len(audio) // 320 * 320].reshape(-1, 320)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    if np.percentile(rms, 90) < 0.01:
        raise Rejected("무음이거나 소리가 작습니다. 마이크를 확인하세요.")
    if np.percentile(rms, 90) < 3 * np.percentile(rms, 10):
        raise Rejected("배경 소음이 큽니다. 조용한 곳에서 다시 시도하세요.")
    regions = get_speech_timestamps(
        audio, min_silence_duration_ms=250, speech_pad_ms=40
    )
    if sum(r["end"] - r["start"] for r in regions) < minimum * sr:
        raise Rejected("말소리가 부족합니다. 한 문장으로 길게 말씀하세요.")
    speech = np.concatenate([audio[r["start"] : r["end"]] for r in regions])
    check_model()
    vector = voice_id.embed(speech)
    if (
        vector.shape != (256,)
        or not np.isfinite(vector).all()
        or not np.isclose(np.linalg.norm(vector), 1, atol=0.001)
    ):
        raise Rejected("목소리 특징을 확인하지 못했습니다.")
    return vector


class Profile:
    def __init__(self, path=None):
        self.path = PROFILE if path is None else Path(path)
        self.vector = None
        self.enabled = False
        self.broken = False
        try:
            data = win32crypt.CryptUnprotectData(
                self.path.read_bytes(), None, None, None, 1
            )[1]
            vec = np.frombuffer(data[1:], dtype="<f4")
            if (
                len(vec) != 256
                or data[0] not in (0, 1)
                or not np.isclose(np.linalg.norm(vec), 1, atol=0.001)
            ):
                raise ValueError
            self.vector = vec
            self.enabled = bool(data[0])
        except FileNotFoundError:
            pass
        except Exception:
            self.broken = True

    @property
    def state(self):
        if self.broken:
            return "등록 정보 오류"
        if self.vector is None:
            return "미등록"
        return "인증 켜짐" if self.enabled else "인증 꺼짐"

    def save(self, vector, enabled):
        data = bytes([int(enabled)]) + vector.astype("<f4").tobytes()
        blob = win32crypt.CryptProtectData(data, "OpenUltron-KR", None, None, None, 1)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as tmp:
            tmp.write(blob)
        try:
            os.replace(tmp.name, self.path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        self.vector = vector
        self.enabled = enabled
        self.broken = False

    def enroll(self, vectors):
        if len(vectors) != len(LINES) or any(
            v.shape != (256,) or not np.isfinite(v).all() for v in vectors
        ):
            raise Rejected("세 문장을 모두 다시 녹음하세요.")
        if np.min(np.inner(vectors, vectors)) < THRESHOLD:
            raise Rejected(
                "세 녹음의 목소리가 일치하지 않습니다. 처음부터 다시 녹음하세요."
            )
        center = np.mean(vectors, axis=0)
        self.save(center / np.linalg.norm(center), True)

    def toggle(self):
        if self.vector is None:
            raise Rejected("먼저 목소리를 등록하세요.")
        self.save(self.vector, not self.enabled)

    def delete(self):
        self.path.unlink(missing_ok=True)
        self.vector = None
        self.broken = self.enabled = False

    def verify(self, audio, *, testing=False):
        if self.broken or self.vector is None or not (self.enabled or testing):
            raise Rejected(
                "목소리를 등록하고 인증을 켜세요. 키보드와 화면 버튼은 사용 가능합니다."
            )
        if float(embedding(audio) @ self.vector) < THRESHOLD:
            raise Rejected("등록된 목소리와 일치하지 않습니다.")
