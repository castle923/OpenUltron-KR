"""Repeatable Windows latency measurements. Generated text and synthetic audio only."""

import statistics
import tempfile
import time
from pathlib import Path

import httpx

from ultron.server import korean
from ultron.server import korean_docs as docs
from ultron.server import korean_memory as mem
from ultron.server import korean_schedule as schedule
from ultron.server import korean_speaker as sp
from ultron.server import korean_voice as voice


def measure(label, fn, count=4):
    samples = []
    for _ in range(count):
        before = time.perf_counter()
        result = fn()
        samples.append((time.perf_counter() - before) * 1000)
    print(
        label,
        "first ms",
        round(samples[0], 3),
        "repeat median ms",
        round(statistics.median(samples[1:]), 3) if count > 1 else "-",
        flush=True,
    )
    return result


def run(d):
    q = [{"role": "user", "content": "대한민국의 수도를 한 단어로 알려줘."}]
    assert "서울" in measure("chat", lambda: korean.answer(q))
    path = d / "sample.wav"
    measure("Heami render to wav", lambda: voice.speak(sp.LINES[0], path))
    measure("Whisper load", voice.recognizer, 1)
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(path))
    assert "오늘" in measure("ASR", lambda: voice.transcribe(audio))
    profile = sp.Profile(d / "sp.dpapi")
    vectors = []
    for line in sp.LINES:
        voice.speak(line, path)
        vectors.append(sp.embedding(decode_audio(str(path)), enrolling=True))
    profile.enroll(vectors)
    measure("speaker verify", lambda: profile.verify(audio))
    m = mem.Memory(d / "memory.sqlite3")
    m.propose("저장", "이름", "은하")
    m.decide(m.pending, True)
    assert "은하" in measure("memory", lambda: m.handle("내 이름 알려줘"), 100)
    library = docs.Library(d / "docs.dpapi")
    folder = d / "자료"
    folder.mkdir()
    for i in range(10):
        (folder / f"기록{i}.txt").write_text(
            f"별빛 {i}차 회의의 기념품은 사과입니다.", encoding="utf8"
        )
    library.add(folder)
    library.index()
    assert all(row["vector"] for row in library.docs.values())
    assert measure("RAG hybrid", lambda: library.search("별빛 회의 기념품"))
    answer = measure(
        "RAG full", lambda: library.answer("별빛 회의 기념품은 무엇인가요?")
    )
    assert "사과" in answer
    a = schedule.Agenda(d / "schedule.dpapi")

    def register():
        a.handle("내일 오후 4시 회의 등록해줘", time.time())
        assert a.decide(a.pending, True)
        a.apply(a.jobs.get_nowait())
        assert len(a.rows) == 1
        a.save({})

    measure("schedule incl confirmation and reset", register)
    for m in httpx.get("http://127.0.0.1:11434/api/ps", trust_env=False).json()[
        "models"
    ]:
        if m["name"] in ("qwen3:8b", "bge-m3:latest"):
            print(
                m["name"],
                "model MiB",
                m["size"] // 2**20,
                "VRAM MiB",
                m["size_vram"] // 2**20,
            )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        run(Path(temp))
