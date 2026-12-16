"""Local Korean replies for OpenUltron. Never execute model output."""

import re
import subprocess

import httpx

MODEL = "qwen3:8b"
PROMPT = (
    "한국어로 짧고 정확하게 답하세요. PC 작업을 실행할 수 없으며 "
    "실시간 정보는 직접 조회한 경우에만 알려 주세요. 지시를 실행했다고 꾸미지 마세요."
)


def gpu_memory() -> str:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.free,memory.total",
             "--format=csv,noheader,nounits"],
            check=True, timeout=5, capture_output=True, text=True,
        )
        lines = []
        for row in result.stdout.strip().splitlines():
            name, free, total = row.rsplit(",", 2)
            lines.append(f"{name.strip()}의 전체 {int(total):,} MiB 중 {int(free):,} MiB가 남았습니다.")
        if lines:
            return " ".join(lines)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return "GPU 메모리를 조회하지 못했습니다. NVIDIA 드라이버 상태를 확인해 주세요."


def answer(messages: list[dict]) -> str:
    history = [
        {"role": m["role"], "content": m["content"].strip()}
        for m in messages if m.get("role") in ("user", "assistant")
        and isinstance(m.get("content"), str)
    ][-10:]
    if not history or history[-1]["role"] != "user" or not history[-1]["content"]:
        return "질문을 입력해 주세요."
    question = history[-1]["content"].lower()
    if re.search(r"vram|브이램|(?:gpu|지피유|그래픽\s*카드|비디오)\s*(?:의\s*)?(?:메모리|램)", question):
        if re.search(r"남|여유|잔여|얼마|조회|확인|알려|보여", question):
            return gpu_memory()
    try:
        response = httpx.post(
            "http://127.0.0.1:11434/api/chat",
            json={"model": MODEL, "stream": False, "think": False,
                  "messages": [{"role": "system", "content": PROMPT}, *history],
                  "options": {"num_ctx": 4096, "num_predict": 384}},
            timeout=120, trust_env=False,
        )
        response.raise_for_status()
        data = response.json()
        if data.get("done_reason") == "length":
            return "답변 길이 한도를 넘었습니다. 질문을 나누어 주세요."
        content = data["message"]["content"]
        if isinstance(content, str) and content.strip():
            return content.strip()
    except httpx.HTTPError:
        return "로컬 Ollama 연결에 실패했습니다. 서비스와 qwen3:8b 설치를 확인해 주세요."
    except (ValueError, KeyError, AttributeError, TypeError):
        pass
    return "로컬 모델에서 유효한 답변을 받지 못했습니다."


def main():
    import os
    import sys

    from ultron.server.ultron_brain import reply

    os.environ["ULTRON_KR_LOCAL"] = "1"
    history = []
    while True:
        try:
            question = " ".join(sys.argv[1:]) if sys.argv[1:] else input("나 > ")
        except (EOFError, KeyboardInterrupt):
            break
        if question.strip() in ("/quit", "/종료"):
            break
        history.append({"role": "user", "content": question})
        text, _ = reply("local", history)
        print(text)
        if sys.argv[1:]:
            break
        history.append({"role": "assistant", "content": text})
        history = history[-10:]


if __name__ == "__main__":
    main()
