"""Offline Ollama evaluation on disposable Korean files. No user paths."""

import sqlite3
import statistics
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

from ultron.server.korean_docs import EMPTY, Library, clean

PROJECTS = (
    "은하수 해바라기 파랑새 달맞이 무지개 소나무 물안개 종달새 여름밤 아침별".split()
)
TOPICS = [
    ("참여 인원", "명", "참여 인원은 몇 명이야", "함께 일하는 사람 수를 알려줘"),
    ("설비 예산", "만원", "설비 예산은 얼마야", "장비 구입에 쓸 돈은 얼마야"),
    ("교육 시간", "분", "교육 시간은 몇 분이야", "수업이 얼마나 오래 걸려"),
    ("배송 수량", "상자", "배송 수량은 몇 상자야", "택배로 보낸 박스는 몇 개야"),
    ("회의 장소", "호실", "회의 장소가 어디야", "모임은 어느 방에서 진행해"),
    ("문서 보존 기간", "일", "", ""),
    ("정기 점검 간격", "개월", "", ""),
    ("방문 고객", "명", "", ""),
    ("창고 면적", "평", "", ""),
    ("출장 거리", "km", "", ""),
]


def fixtures(folder):
    questions = []
    for i, p in enumerate(PROJECTS):
        for j, (topic, unit, direct, similar) in enumerate(TOPICS):
            n = i * 10 + j
            path = folder / f"기록 {n:03}.txt"
            answer = f"{137 + n * 7}{unit}"
            path.write_text(f"{p} 사업의 {topic}은 {answer}입니다.", encoding="utf8")
            if direct:
                questions.append(
                    (
                        f"{p} 사업 문서에서 {direct if i % 2 == 0 else similar}?",
                        str(path),
                        answer,
                    )
                )
    return questions


def resources():
    print(
        "RAM MiB",
        round(psutil.Process().memory_info().rss / 2**20, 1),
        "available GiB",
        round(psutil.virtual_memory().available / 2**30, 2),
        "VRAM",
        subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True,
        ).strip(),
    )


def run(tmp):
    folder = tmp / "가상 자료"
    folder.mkdir()
    qs = fixtures(folder)
    lib = Library(tmp / "documents.dpapi")
    lib.add(folder)
    resources()
    for count in (100, 1000):
        if count == 1000:
            lib = Library(tmp / "full.dpapi")
            lib.add(folder)
            for i in range(100, 1000):
                (folder / f"문서{i}.md").write_text(
                    f"# 일반 업무 {i}\n기타 자료 분류 번호는 {i}입니다.",
                    encoding="utf8",
                )
        start = time.perf_counter()
        psutil.cpu_percent()
        print(lib.index(), lib.errors[:2])
        assert len(lib.docs) == count and all(d["vector"] for d in lib.docs.values())
        print(
            "index seconds",
            round(time.perf_counter() - start, 3),
            "CPU system",
            psutil.cpu_percent(),
            "disk",
            lib.path.stat().st_size,
        )
        resources()
        db = sqlite3.connect(":memory:")
        db.execute(
            "CREATE VIRTUAL TABLE docs USING fts5(k UNINDEXED,t,tokenize='trigram')"
        )
        db.executemany(
            "INSERT INTO docs VALUES(?,?)",
            [(k, d["chunks"][0][1]) for k, d in lib.docs.items()],
        )
        for mode in ("like", "fts", "keyword", "semantic", "hybrid"):
            durations = []
            hits = [0, 0]
            for i, (q, key, _) in enumerate(qs):
                t = time.perf_counter()
                words = clean(q)
                if mode == "fts":
                    terms = " OR ".join('"' + w + '"' for w in words if len(w) >= 3)
                    keys = (
                        [
                            x[0]
                            for x in db.execute(
                                "SELECT k FROM docs WHERE t MATCH ? "
                                "ORDER BY rank LIMIT 5",
                                (terms,),
                            )
                        ]
                        if terms
                        else []
                    )
                elif mode == "like":
                    expr = "+".join("(t LIKE ?)" for w in words)
                    keys = [
                        x[0]
                        for x in db.execute(
                            "SELECT k FROM docs ORDER BY " + expr + " DESC LIMIT 5",
                            ["%" + w + "%" for w in words],
                        )
                    ]
                else:
                    keys = [h[0] for h in lib.search(q, mode, 5)]
                durations.append(1000 * (time.perf_counter() - t))
                hits[i // 5 % 2] += key in keys
            print(
                count, mode, hits, "median ms", round(statistics.median(durations), 2)
            )
        db.close()
        if count == 100:
            correct = 0
            durations = []
            for i, (q, key, ans) in enumerate(qs):
                start = time.perf_counter()
                result = lib.answer(q)
                durations.append(time.perf_counter() - start)
                ok = (
                    ans in result.splitlines()[0].replace(" ", "")
                    and lib.hits[0][0] == key
                    and ans in result.split("“")[-1].replace(" ", "")
                )
                correct += ok
                print(i, ok, result[:100].replace("\n", " "))
            print(
                "correct",
                correct,
                "median seconds",
                round(statistics.median(durations), 3),
            )
            print(
                "missing",
                lib.answer("은하수 사업 문서에서 대표자의 생년월일은 언제야?") == EMPTY,
            )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
