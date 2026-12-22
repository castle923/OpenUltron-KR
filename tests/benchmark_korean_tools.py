"""Non-executing tool selection benchmark. Run with PYTHONPATH=src."""

import json
import statistics
import time

from ultron.server.korean_pc import select_tool

CASES = {
    "time": ["지금 몇 시야?", "현재 시각을 알려 줘"],
    "date": ["오늘 날짜 알려줘.", "오늘은 몇 월 며칠이야?"],
    "cpu": ["CPU 사용량이 얼마나 돼?", "프로세서 사용률 확인해 줘"],
    "ram": ["메모리 얼마나 남았어?", "램 전체 용량과 사용량 보여 줘"],
    "temperature": ["그래픽카드 온도 확인해 줘.", "지금 GPU 몇 도야?"],
    "gpu": ["GPU 사용률은?", "그래픽 카드가 얼마나 일하고 있어?"],
    "vram": ["GPU 메모리가 얼마나 남았어?", "비디오램 사용량 보여줘"],
    "disk": ["C드라이브 용량 확인해 줘.", "시 드라이브에 빈 공간이 얼마나 있어?"],
    "drives": ["연결된 드라이브 목록 알려 줘", "현재 연결된 디스크들 보여 줘"],
    "programs": ["현재 실행 중인 프로그램 알려줘.", "열려 있는 앱 목록을 보여줘"],
    "top_memory": [
        "메모리를 가장 많이 사용하는 프로그램이 뭐야?",
        "램을 많이 쓰는 프로세스 순위 알려 줘",
    ],
    "cpu gpu": ["CPU와 GPU 상태를 같이 알려줘.", "GPU랑 CPU 사용률 보여줘"],
    "open_app notepad": ["메모장 실행해 줘."],
    "open_app calculator": ["계산기 켜 줘."],
    "open_app chrome": ["크롬 열어 줘."],
    "open_app edge": ["엣지를 실행해 줘"],
    "open_app explorer": ["파일 탐색기 열어줘"],
    "open_app taskmgr": ["작업 관리자를 띄워 줘"],
    "open_app settings": ["윈도우 설정 열어줘"],
    "cancel": ["실행 취소해.", "방금 요청은 하지 마."],
}


def run():
    timings = []
    correct = 0
    for key, questions in CASES.items():
        expected = tuple(key.split())
        if expected[0] not in ("open_app", "cancel"):
            expected = ("pc_status", *expected)
        for text in questions:
            start = time.perf_counter()
            actual = select_tool(text)
            timings.append(time.perf_counter() - start)
            correct += actual == expected
            print(
                json.dumps(
                    [text, expected, actual, round(timings[-1], 3)], ensure_ascii=False
                ),
                flush=True,
            )
    print(correct, len(timings), statistics.median(timings[1:]), max(timings))


if __name__ == "__main__":
    run()
