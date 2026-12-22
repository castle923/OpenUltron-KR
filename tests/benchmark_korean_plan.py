"""Real qwen3:8b plan generation. Nothing is executed. Run with PYTHONPATH=src.

Each case lists the acceptable tool sequences. A single-item sequence means the
request must be answered without the planning model.
"""

import json
import statistics
import sys
import time

CASES = [
    ("계산기를 열고 시스템 메모리 상태를 알려줘", ["실행 상태"]),
    ("메모장을 열고 오늘 일정을 보여줘", ["실행 일정"]),
    ("크롬을 실행하고 GPU 온도를 알려줘", ["실행 상태"]),
    ("이번 주 일정을 보여주고 가장 가까운 회의를 알려줘", ["일정 일정"]),
    ("회의록을 찾아서 요약하고 다음 회의 날짜를 알려줘", ["문서 문서 문서"]),
    ("25분 집중 타이머와 5분 휴식 타이머를 설정해줘", ["일정 일정"]),
    ("프로젝트 계획서를 읽고 마감일을 날짜순으로 정리해줘", ["문서 문서"]),
    ("최근 회의록 두 개를 비교하고 변경된 내용을 요약해줘", ["문서 문서"]),
    ("오늘 일정을 확인하고 관련 문서를 찾아줘", ["일정 문서"]),
    ("CPU 사용률을 확인하고 내일 일정을 보여줘", ["상태 일정"]),
    ("은하수 계획서를 찾아서 요약해줘", ["문서 문서"]),
    ("오늘 날짜를 알려주고 오늘 일정을 보여줘", ["상태 일정"]),
    ("작업 관리자를 열고 메모리를 가장 많이 쓰는 프로그램을 알려줘", ["실행 상태"]),
    ("파일 탐색기를 열고 C 드라이브 남은 공간을 알려줘", ["실행 상태"]),
    ("10분 타이머를 맞추고 오늘 일정을 알려줘", ["일정 일정"]),
    ("내일 오전 9시에 회의를 등록하고 이번 주 일정을 보여줘", ["일정 일정"]),
    ("보고서를 찾아서 핵심 내용을 정리하고 GPU 상태도 알려줘", ["문서 문서 상태"]),
    ("설명서를 찾아서 설치 방법을 알려줘", ["문서 문서"]),
    ("지금 몇 시인지 알려주고 3분 타이머를 맞춰줘", ["상태 일정"]),
    ("메모장을 열고 계산기도 열어줘", ["실행 실행"]),
    ("회의록을 찾아서 결정 사항을 정리해줘", ["문서 문서"]),
    ("타이머가 얼마나 남았는지 알려주고 GPU 온도도 알려줘", ["일정 상태"]),
    ("다음 주 일정을 보여주고 반복 일정도 보여줘", ["일정 일정"]),
    ("엣지를 열고 오늘 날짜를 알려줘", ["실행 상태"]),
    ("계획서를 찾아서 출시일을 알려주고 요약도 해줘", ["문서 문서 문서"]),
    ("GPU 메모리를 확인하고 메모장을 열어줘", ["상태 실행"]),
    ("오늘 일정을 보여주고 5분 뒤에 알려줘", ["일정 일정"]),
    ("윈도우 설정을 열고 디스크 용량을 알려줘", ["실행 상태"]),
    ("회의록 두 개를 찾아서 비교해줘", ["문서 문서"]),
    ("5분 타이머와 10분 타이머를 맞춰줘", ["일정 일정"]),
    ("실행 중인 프로그램을 확인하고 오늘 일정도 알려줘", ["상태 일정"]),
    ("PDF 파일을 찾아서 첫 번째 문서를 요약해줘", ["문서 문서"]),
    ("내일 일정을 보여주고 모레 일정도 보여줘", ["일정 일정"]),
    ("계산기를 켜고 CPU와 GPU 상태를 알려줘", ["실행 상태", "실행 상태 상태"]),
    ("연결된 드라이브를 확인하고 문서에서 설치 방법을 찾아줘", ["상태 문서"]),
    ("매일 오전 8시에 알림을 등록하고 오늘 일정을 보여줘", ["일정 일정"]),
    ("보고서를 찾고 계산기를 열어줘", ["문서 실행"]),
    ("계획서를 찾아서 요약하고 메모장을 열어줘", ["문서 문서 실행"]),
    ("15분 타이머를 맞추고 계산기를 열어줘", ["일정 실행"]),
    ("이번 달 일정을 보여주고 회의 일정만 다시 보여줘", ["일정 일정"]),
    ("회의록을 찾아서 요약하고 CPU 사용률을 알려줘", ["문서 문서 상태"]),
    ("크롬을 열고 엣지도 열어줘", ["실행 실행"]),
    ("오늘 일정을 알려주고 프랑스 수도가 어디인지 알려줘", ["일정 대화"]),
    ("메모리 사용량을 알려주고 재미있는 농담도 해줘", ["상태 대화"]),
    # One handler already covers these. The planning model must not be called.
    ("지금 시각을 알려주고 메모리 사용량도 알려줘", ["상태"]),
    ("CPU와 GPU 상태를 확인하고 메모리 사용량도 알려줘", ["상태"]),
    (
        "지금 열려 있는 프로그램을 확인하고 메모리를 가장 많이 사용하는 프로그램을 알려줘",
        ["상태"],
    ),
    ("오늘 날짜를 알려주고 지금 몇 시인지도 알려줘", ["상태"]),
    ("GPU 온도를 확인하고 GPU 사용률도 알려줘", ["상태"]),
    ("내일 오전 10시에 회의를 등록하고 30분 전에 알려줘", ["일정"]),
    ("모레 오후 2시에 발표를 등록하고 1시간 전에 알려줘", ["일정"]),
    ("회의록에서 다음 회의 날짜를 찾아서 일정에 등록해 줘", ["문서"]),
]


def run():
    from ultron.korean_hud import route
    from ultron.server import korean_context as ctx

    timings = []
    correct = total = skipped = 0
    for text, accepted in CASES:
        if " " not in accepted[0]:
            skipped += 1
            continue
        total += 1
        start = time.perf_counter()
        raw = None
        try:
            raw = ctx.propose(text)
            steps, why = ctx.check(raw, text, route)
        except Exception as exc:
            steps, why = [], type(exc).__name__
        timings.append(time.perf_counter() - start)
        tools = " ".join(s.tool for s in steps)
        ok = tools in accepted
        correct += ok
        print(
            json.dumps(
                [ok, text, tools or why, [s.command for s in steps] or raw, round(timings[-1], 2)],
                ensure_ascii=False,
            ),
            flush=True,
        )
    print(
        f"정확 {correct}/{total} ({correct / total:.1%}) · 모델 미사용 {skipped}건 · "
        f"중앙값 {statistics.median(timings[1:]):.2f}초 · 최대 {max(timings):.2f}초 · "
        f"첫 호출 {timings[0]:.2f}초"
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    run()
