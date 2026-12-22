"""Goal 11 integrated run: real HUD and local model, disposable state.

    python tests/benchmark_korean_context.py [seconds] [trace]

trace: also record where memory grows (Python heap, Tcl objects, allocation sites).
It slows Python down, so timings of a traced run are not comparable.

Programs are never launched: the launcher is replaced, approvals are counted.
"""

import gc
import json
import os
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import timeit
import tkinter as tk
import tracemalloc
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import psutil


def vram():
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return int(out.stdout.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return 0


def run(d, seconds, trace=False):
    os.environ["LOCALAPPDATA"] = str(d)
    from ultron.korean_hud import Hud
    from ultron.server import korean_config as cfg
    from ultron.server import korean_context as kc
    from ultron.server import korean_pc as pc
    from ultron.server import korean_schedule as s

    assert cfg.FILE.is_relative_to(d) and s.STORE.is_relative_to(d)
    day = datetime.now() + timedelta(days=9)
    date = f"{day.year}년 {day.month}월 {day.day}일"
    folder = d / "sample"
    folder.mkdir()
    (folder / "은하수 계획서.txt").write_text(
        f"은하수 프로젝트 계획서입니다. 설계 마감일은 {date}입니다. "
        "담당자는 개발팀입니다. 예산은 300만 원입니다.",
        encoding="utf8",
    )
    (folder / "별빛 회의록.txt").write_text(
        f"별빛 회의록입니다. 다음 회의는 {date} 오후 2시입니다. "
        "결정 사항은 시험 일정을 한 주 연장하는 것입니다.",
        encoding="utf8",
    )
    proc = psutil.Process()
    root = tk.Tk()
    a = Hud(root)
    lines = []
    line = a.line
    a.line = lambda role, text: (
        lines.append(text) if role == "울트론" else None,
        line(role, text),
    )
    times = defaultdict(list)
    plans = []
    count = defaultdict(int)
    propose = kc.propose

    def timed(text):
        start = time.perf_counter()
        try:
            return propose(text)
        finally:
            times["계획 생성"].append(time.perf_counter() - start)

    def wait(check, timeout=240):
        end = time.monotonic() + timeout
        while not check() and time.monotonic() < end:
            root.update()
            time.sleep(0.015)
        root.update()
        assert check(), "시간 초과"

    def say(text, kind):
        n = len(lines)
        start = time.perf_counter()
        a.start(text)
        wait(lambda: not a.busy and not a.context.runnable() and len(lines) > n)
        times[kind].append(time.perf_counter() - start)
        return lines[-1]

    def schedule(yes):
        """Decide the open schedule approval. Returns False when there is none."""
        if not a.agenda.pending:
            return False
        wait(lambda: a.dialog is not None)
        rows = len(a.agenda.rows)
        n = len(lines)
        count["일정 승인" if yes else "일정 취소"] += 1
        a.dialog.decide(a.agenda.pending, yes)
        wait(lambda: not a.busy and not a.context.runnable() and len(lines) > n)
        if not yes:
            assert len(a.agenda.rows) == rows, "취소했는데 일정이 바뀜"
        return True

    samples = []
    growth = []  # [minute, heap MiB, objects, Tcl commands, images, text tags, text lines]
    shots = []

    def sample(cycle):
        if trace:
            gc.collect()
            growth.append(
                [
                    round((time.monotonic() - begin) / 60, 1),
                    round(tracemalloc.get_traced_memory()[0] / 2**20, 2),
                    len(gc.get_objects()),
                    len(root.tk.call("info", "commands")),
                    len(root.tk.call("image", "names")),
                    len(a.log.tag_names()),
                    int(a.log.index("end").split(".")[0]),
                ]
            )
            if cycle in (20, 40) or not shots:
                shots.append(tracemalloc.take_snapshot())
        samples.append(
            (
                cycle,
                round(proc.memory_info().rss / 2**20, 1),
                proc.cpu_percent(),
                threading.active_count(),
                proc.num_handles(),
                vram(),
                a.context.size(),
                round((time.monotonic() - begin) / 60, 1),
                round(proc.memory_full_info().uss / 2**20, 1),
            )
        )

    with (
        patch.object(
            pc, "launch", return_value="계산기 창이 열린 것을 확인했습니다."
        ) as launch,
        patch.object(kc, "propose", side_effect=timed),
    ):
        try:
            a.initialize()
            a.read.set(False)
            wait(lambda: not a.checker.is_alive())
            a.library.add(folder)
            a.library.index(semantic=False)
            proc.cpu_percent()
            if trace:
                tracemalloc.start(8)
            begin = time.monotonic()
            cycle = 0
            while time.monotonic() - begin < seconds:
                cycle += 1
                rows = len(a.agenda.rows)
                # documents, topic change and return
                say("은하수 계획서 찾아줘", "문서 검색")
                say("첫 번째 문서를 요약해줘", "후속(모델)")
                say("CPU 사용률 알려줘", "PC 상태")
                assert a.context.current == "상태"
                assert "문서 주제로" in say("아까 그 문서로 돌아가 줘", "맥락 응답")
                say("방금 결과 다시 보여줘", "맥락 응답")
                say("현재 선택 대상 알려줘", "맥락 응답")
                assert len(a.agenda.rows) == rows and not launch.call_count - count["실행 승인"]
                # a question for the missing value, then one approval
                assert "몇 시" in say("내일 회의 등록해줘", "맥락 응답")
                assert a.agenda.pending is None
                say("오후 3시", "후속(일정)")
                assert len(a.agenda.rows) == rows, "승인 전에 일정이 저장됨"
                assert schedule(True) and len(a.agenda.rows) == rows + 1
                say("그 일정 취소해줘", "후속(일정)")
                schedule(cycle % 2 == 0)
                # a plan with a program approval
                launched = launch.call_count
                text = say("계산기를 열고 시스템 메모리 상태를 알려줘", "복합 계획")
                assert launch.call_count == launched, "승인 전에 실행됨"
                ticket = a.pc.request
                if ticket:
                    n = len(lines)
                    yes = cycle % 3 != 0
                    count["실행 승인" if yes else "실행 취소"] += 1
                    a.decide(ticket, "승인" if yes else "취소")
                    a.decide(ticket, "승인")  # a repeated click
                    wait(lambda: not a.busy and not a.context.plan and len(lines) > n)
                    assert launch.call_count == launched + yes, "승인과 실행 횟수 불일치"
                    text = lines[-1]
                plans.append(text.splitlines()[0])
                # a plan with two schedule approvals: the first is approved only
                before = len(a.agenda.rows)
                text = say("25분 집중 타이머와 5분 휴식 타이머를 설정해줘", "복합 계획")
                if schedule(True):
                    wait(lambda: a.agenda.pending or not a.context.plan)
                    schedule(False)
                    wait(lambda: not a.busy and not a.context.plan)
                    assert len(a.agenda.rows) == before + 1, "승인 한 번에 일정 두 개"
                    text = lines[-1]
                plans.append(text.splitlines()[0])
                # a lookup plan with a dependency
                text = say("별빛 회의록을 찾아서 결정 사항을 정리해줘", "복합 계획")
                plans.append(text.splitlines()[0])
                assert a.context.plan is None and a.pc.request is None
                say("모든 일정을 삭제해 줘", "후속(일정)")
                schedule(True)
                sample(cycle)
                assert "지웠습니다" in say("대화 초기화", "맥락 응답")
                assert not a.context.topics and not a.history
            elapsed = time.monotonic() - begin
            if trace:
                shots.append(tracemalloc.take_snapshot())
            # the cost of one context lookup, without any model
            a.context.note("상태", "CPU 사용률 알려줘", "CPU 1%", a.library, a.agenda, None, time.time())
            lookup = min(
                timeit.repeat(
                    lambda: a.context.resolve(
                        "오늘 날씨 어때", time.time(), a.library, a.agenda
                    ),
                    number=1000,
                    repeat=5,
                )
            )
        finally:
            a.close()
    left = [t.name for t in threading.enumerate() if t is not threading.main_thread()]
    children = [c.name() for c in proc.children(recursive=True)]

    def stat(v):
        return {
            "n": len(v),
            "중앙값": round(statistics.median(v), 3),
            "최대": round(max(v), 3),
        }

    print(
        json.dumps(
            {
                "실행 시간(초)": round(elapsed),
                "주기": cycle,
                "맥락 조회(ms/건)": round(lookup, 4),
                "처리 시간(초)": {k: stat(v) for k, v in times.items()},
                "계획 결과": {p: plans.count(p) for p in dict.fromkeys(plans)},
                "승인": dict(count),
                "프로그램 실행 호출": launch.call_count,
                "RSS MiB 처음/끝/최대": [samples[0][1], samples[-1][1], max(x[1] for x in samples)],
                "메모리 추이 [분, RSS, 전용 MiB]": [
                    [x[7], x[1], x[8]]
                    for x in samples[:: max(1, len(samples) // 16)]
                ],
                "CPU% 평균": round(statistics.mean(x[2] for x in samples), 1),
                "증가 추적 [분, 힙 MiB, 객체, Tcl 명령, 이미지, 태그, 줄]": growth[
                    :: max(1, len(growth) // 16)
                ],
                "할당 증가 상위(주기 20 이후)": [
                    f"{s.size_diff / 1024:+.0f} KiB {s.count_diff:+d}개 "
                    + " < ".join(
                        f"{Path(f.filename).name}:{f.lineno}" for f in s.traceback[:4]
                    )
                    for s in shots[-1].compare_to(shots[min(1, len(shots) - 1)], "traceback")[:14]
                ]
                if trace
                else [],
                "스레드 처음/끝": [samples[0][3], samples[-1][3]],
                "핸들 처음/끝": [samples[0][4], samples[-1][4]],
                "VRAM MiB 처음/끝/최대": [samples[0][5], samples[-1][5], max(x[5] for x in samples)],
                "맥락 크기 최대(바이트)": max(x[6] for x in samples),
                "남은 스레드": left,
                "남은 자식 프로세스": children,
            },
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), int(sys.argv[1]) if len(sys.argv) > 1 else 1900, "trace" in sys.argv)
