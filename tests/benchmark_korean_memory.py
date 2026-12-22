"""Manual Windows benchmark. Uses disposable synthetic profiles only."""

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

import psutil

from ultron.server.korean_memory import Memory, respond
from ultron.server.korean_pc import Session
from ultron.server.ultron_brain import reply


def gpu():
    return subprocess.check_output(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        text=True,
    ).strip()


def measure(fn, n=25):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    return round(median(times), 3)


def run(folder):
    p = psutil.Process()
    print("rss MiB, system VRAM MiB", round(p.memory_info().rss / 2**20, 1), gpu())
    for n in (100, 1000, 10000):
        path = folder / f"bench{n}.db"
        m = Memory(path)
        rows = [["메모", f"가상 프로젝트 {i:06} 배포 일정", "시험"] for i in range(n)]
        m._write(rows, True)
        m = Memory(path)
        assert len(m.rows) == n
        key = f"{n - 1:06}"
        assert m.find(key) == [n - 1]
        wall = time.perf_counter()
        cpu = time.process_time()
        search = measure(lambda: m.find(key))
        context = measure(lambda: m.context("다음 회의 준비를 도와줘"))
        print(
            n,
            "search, context ms",
            search,
            context,
            "CPU%",
            round(
                100
                * (time.process_time() - cpu)
                / (time.perf_counter() - wall)
                / psutil.cpu_count(),
                2,
            ),
        )

        def save():
            m.propose("수정", "메모", f"가상 프로젝트 변경 {m.revision}", 0)
            assert "완료" in m.decide(m.pending, True)

        print(
            "edit + save ms",
            measure(save, 5),
            "reload ms",
            measure(lambda: Memory(path), 5),
        )
    print("rss MiB, system VRAM MiB", round(p.memory_info().rss / 2**20, 1), gpu())
    os.environ["ULTRON_KR_LOCAL"] = "1"
    empty = Memory(folder / "off.db")
    empty.enabled = False
    path = folder / "on.db"
    m = Memory(path)
    for line in [
        "앞으로 나를 팀장님이라고 불러 줘",
        "답변은 간결하게 해 줘. 기억해 줘.",
        "현재 진행 중인 프로젝트는 OpenUltron-KR이야.",
    ]:
        m.handle(line)
        assert "완료" in m.decide(m.pending, True)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from ultron.server.korean_memory import Memory; import sys; "
            "assert len(Memory(sys.argv[1]).rows)==3",
            str(path),
        ],
        check=True,
    )
    m = Memory(path)
    question = "버전 관리의 장점을 한 문장으로 설명해 줘."
    messages = [{"role": "user", "content": question}]
    pc = Session()

    def ask(person):
        result = respond(person, pc, None, messages, reply, "시험")[0]
        assert "실패" not in result and "유효한 답변" not in result
        return result

    print("cold", measure(lambda: ask(empty), 1), "warm VRAM", gpu())
    for person in (empty, m):
        print("enabled", person.enabled, ask(person))
        print("median ms", measure(lambda: ask(person), 5), "VRAM", gpu())
    messages[0]["content"] = "프로젝트 소개 문구를 한 줄로 써 줘."
    print("project", ask(m))
    pc.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
