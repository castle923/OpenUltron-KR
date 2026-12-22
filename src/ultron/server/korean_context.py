"""Session-only conversation context, follow-up resolution and task plans.

Nothing here is written to disk. The model may only propose steps. Local code
validates them and each step runs through the existing handlers and approvals.
"""

import json
import re
from dataclasses import dataclass, replace
from datetime import datetime

import httpx

from ultron.server import korean_pc as pc
from ultron.server import korean_schedule as sch
from ultron.server.korean import MODEL
from ultron.server.korean_docs import DOC
from ultron.server.korean_memory import SECRET, compact

TTL = 900  # seconds a referent stays usable
ASK_TTL = 120
PLAN_TTL = 300
KEEP = 1200  # characters kept of one result
MAX_STEPS = 5
TOOLS = ("상태", "실행", "일정", "문서", "기억", "대화")
READY, RUN, WAIT, APPLY = "실행 준비", "작업 실행 중", "사용자 승인 대기", "적용 중"
DONE, FAIL, STOP, LATE, SKIP = (
    "작업 완료",
    "작업 실패",
    "사용자 취소",
    "승인 만료",
    "선행 작업 미완료",
)
OPEN = (READY, RUN, WAIT, APPLY)
NAMES = {
    "notepad": "메모장",
    "calculator": "계산기",
    "explorer": "파일 탐색기",
    "chrome": "크롬",
    "edge": "엣지",
    "taskmgr": "작업 관리자",
    "settings": "윈도우 설정",
}
FAILED = re.compile(
    r"^(?:로컬 Ollama 연결에 실패|로컬 모델에서 유효한|로컬 도구 선택에 실패|처리 오류)|"
    r"확인 가능한 문서 근거가 없습니다|문서 색인 손상|저장소 오류|지원하지 않는 작업|"
    r"조회하지 못했습니다|실행하지 않았습니다|허용된 앱 하나의|허용할 폴더를 추가|"
    r"실행 파일을 찾지 못했습니다|먼저 비교할 문서"
)

END = r"(?:해|해줘|줘|주세요|해주세요|해줄래|해봐)?"
RESET = re.compile(
    r"(?:현재|지금|이전)?(?:대화|맥락|대화맥락|대화내용|대화기록)(?:을|를)?(?:모두|전부)?"
    rf"(?:초기화|리셋|삭제|지워|비워){END}|새대화(?:시작)?{END}"
)
STOPWORK = re.compile(
    r"(?:현재|지금|진행중인|전체|모든|남은)?(?:작업|계획)(?:을|를)?(?:모두|전부)?"
    rf"(?:취소|중단|중지|그만){END}"
)
PROGRESS = re.compile(
    r"(?:현재|지금)?(?:진행중인|진행중|남은)?작업(?:이|은|을)?"
    r"(?:목록|상태|현황|확인|뭐야|뭐있어|있어|보여줘|알려줘|확인해줘)+|"
    r"어디까지(?:했어|됐어|진행됐어)"
)
LAST = r"(?:방금|직전|이전|아까|마지막)?(?:그)?(?:결과|답변|답|내용|것|거)?(?:을|를)?"
AGAIN = re.compile(LAST + r"다시(?:한번)?(?:보여|표시해|띄워)(?:줘|주세요)?")
READ = re.compile(LAST + r"(?:다시)?(?:한번)?(?:더)?읽어(?:줘|주세요|줄래)")
WHICH = re.compile(
    r"(?:현재|지금)(?:선택한|선택된|선택)?(?:대상|문서|일정|주제|맥락)(?:이|가|은|는)?"
    r"(?:뭐야|뭐지|무엇|알려줘|보여줘|확인|확인해줘)|"
    r"(?:무슨|어떤)(?:얘기|이야기|주제)(?:를)?하고있(?:었지|었어|어|지)"
)
BACK = re.compile(
    r"(?:아까|이전|전|방금)?(?:그)?"
    r"(회의록|문서|파일|계획서|보고서|검색결과|일정|주제|얘기|이야기)?(?:으)?로"
    r"(?:다시)?돌아가(?:줘|자|주세요)?|이전주제(?:로)?"
)
REDO = re.compile(
    r"(?:방금|아까)?(?:그거|그것|것|거)?(?:을|를)?(?:같은조건으로)?(?:다시|한번더|또)"
    r"(?:한번)?(?:더)?(?:해|해줘|해봐|해주세요|실행해줘|조회해줘|확인해줘|알려줘)|"
    r"같은조건으로(?:다시)?(?:해줘|해주세요|한번더)?"
)
MORE = re.compile(r"이어서(?:해줘|해|계속해줘|진행해줘)?|계속(?:해줘|해|진행해줘)")
STYLE = re.compile(
    r"(?:조금|좀)?(?:더)?(?:자세하게|자세히|상세하게|상세히|길게|짧게|간단히|간단하게|"
    r"간략히|쉽게)(?:요약|설명|정리|말)?(?:해|해줘|해주세요)?|"
    r"(?:한줄로|세줄로|표로|목록으로|번호로)(?:요약|정리)?(?:해줘|해주세요)?|요약해줘"
)
QUIT = re.compile(r"취소|됐어|아니야|아니요|그만|안할래|하지마")
DEM = r"(?:^|\s)(?:그|이|저|해당|방금|아까)\s*(?:그\s*|말한\s*|찾은\s*|본\s*|등록한\s*|연\s*)?"
REF_DOC = re.compile(DEM + r"(?:문서|파일|회의록|계획서|보고서|자료|설명서)")
REF_SCH = re.compile(DEM + r"(?:일정|회의(?!록)|알림|알람|타이머|약속)")
REF_APP = re.compile(DEM + r"(?:프로그램|앱)")
REF_ANY = re.compile(
    r"(?:^|\s)(?:그거|이거|저거|그것|이것|저것|그걸|이걸|방금\s*(?:것|거|걸)|"
    r"아까\s*(?:그거|말한\s*(?:것|거|걸))|거기|여기)(?=\s|[에은는을를도만이가의,.?!]|$)"
)
COUNT = {"첫": 1, **sch.NUM}
ORD = re.compile(
    r"(?:(첫|두|세|네|다섯|여섯|일곱|여덟|아홉|열|\d{1,2})\s*번\s*째|(\d{1,2})\s*번(?!\s*째)|"
    r"(마지막(?!\s*날)|맨\s*끝)|((?:가장|제일)\s*최근|최신))"
    r"\s*(문서|파일|회의록|계획서|보고서|일정|회의|것|거|걸|항목|결과)?"
)
JOIN = re.compile(
    r"(?:(?:하|주|열|켜|찾|읽|맞추|띄우)고|(?:찾아|읽어|열어|확인해|검색해)서|그리고|"
    r"(?:한|하고)\s*(?:다음|뒤|후)에?)\s+(?!있|싶)(?=\S)"
)
BAD = re.compile(r"https?://|[a-z]:\\|[<>{}|;&$`]|powershell|cmd\.exe|\.exe\b", re.I)
# A step may not introduce a destructive verb the user did not say.
DANGER = re.compile("삭제|지워|제거|취소|종료|재부팅|포맷|이동|옮겨|덮어|전송|보내")
WHEN = (sch.REL, sch.DATE, sch.WEEK, sch.CLOCK, sch.DURATION)


@dataclass
class Topic:
    command: str
    result: str
    at: float
    data: tuple = ()


@dataclass
class Ask:
    kind: str  # 일정, 선택 or 인용
    base: object
    at: float


@dataclass
class Step:
    id: int
    tool: str
    command: str
    after: tuple
    risk: str
    state: str = READY
    result: str = ""


@dataclass
class Plan:
    text: str
    steps: list
    at: float
    rounds: int = 0
    ticket: object = None


@dataclass
class Outcome:
    text: str = ""  # command for the normal handlers
    reply: str = ""  # final answer, nothing else runs
    kind: str = ""  # forced route
    speak: bool = False
    quiet: bool = False  # never read aloud
    reset: bool = False
    open: bool = False
    resume: bool = False


def ordinal(text):
    m = ORD.search(text)
    if not m:
        return 0, None
    if m[1] or m[2]:
        return (COUNT[m[1]] if m[1] in COUNT else int(m[1] or m[2])), m
    return (-1 if m[3] else "recent"), m


def swap(text, m, new):
    return re.sub(r"\s+", " ", text[: m.start()] + " " + new + text[m.end() :]).strip()


def lead(text):
    """Rewrite a spoken lead time to the minutes the schedule parser accepts."""
    text = re.sub(r"하루\s*전", "1440분 전", text)
    text = re.sub(
        r"(\d+)\s*시간\s*전", lambda m: f"{int(m[1]) * 60}분 전", text
    )
    return re.sub(r"(\d+)\s*일\s*전", lambda m: f"{int(m[1]) * 1440}분 전", text)


def slots(answer):
    """Only the date and time words of an answer. Everything else is dropped."""
    answer = lead(answer)
    before = re.search(r"\d+\s*분\s*전", answer)
    body = answer[: before.start()] if before else answer
    found = sorted(
        (m.start(), m[0].strip()) for rx in WHEN for m in rx.finditer(body)
    )
    words = []
    for _, word in found:
        if not any(word in other for other in words):
            words.append(word)
    return " ".join(words), before[0] if before else ""


def missing(text):
    """A question for the one required value a new schedule still lacks."""
    q = compact(text)
    if (
        SECRET.search(q)
        or DOC.search(q)
        or re.search(
            "하지마|말아줘|취소|삭제|변경|수정|미뤄|멈춰|정지|중지|해제|꺼줘|재개|"
            "보여|목록|남았|뭐야|언제",
            q,
        )
    ):
        return ""
    repeat = re.search("매일|매주|매월|매달|평일|주말", q)
    if "타이머" in q:
        if not re.search("맞춰|설정|시작|등록|켜줘", q) or sch.DURATION.search(text):
            return ""
        return "얼마 동안 설정할까요?"
    if not re.search("등록|맞춰|예약|깨워|잡아|설정해", q) and not (
        repeat and re.search("알려|알림", q)
    ):
        return ""
    if not re.search("회의|일정|알림|알람|약속|리마인더|미팅|모임", q) and not repeat:
        return ""
    if "매주" in q and not sch.WEEK.search(text):
        return "매주 무슨 요일에 알려드릴까요?"
    if re.search("매월|매달", q) and not (
        sch.DATE.search(text) or re.search("마지막날|월말", q)
    ):
        return "매월 며칠에 알려드릴까요?"
    if re.search("이번주|다음주", q) and not sch.WEEK.search(text):
        return "무슨 요일로 할까요?"
    clock = sch.CLOCK.search(text)
    if not clock:
        day = next((d for d in ("오늘", "내일", "모레") if d in q), "")
        return (day + " 몇 시로 할까요? 오전·오후를 함께 알려 주세요.").strip()
    if clock[2] and not clock[1] and not clock[4] and sch.number(clock[2]) <= 12:
        return "오전인가요, 오후인가요?"
    return ""


def merge(base, answer):
    phase = re.fullmatch(
        r"(오전|오후|아침|저녁|밤|점심)(?:이야|이요|요|으로|입니다|에)?", compact(answer)
    )
    clock = sch.CLOCK.search(base)
    if phase and clock and not clock[1]:
        return base[: clock.start()] + " " + phase[1] + " " + base[clock.start() :]
    when, before = slots(answer)
    return " ".join(s for s in (when, base, before) if s)


def kind_of(text, route):
    """The local tool for one command. Empty when a plan may not contain it."""
    kind = route(text)
    if kind in ("일정", "문서", "대화"):
        return kind
    q = pc.compact(text)
    if kind != "기본" or pc.UNSUPPORTED.search(q):
        return ""
    if pc.explicit_app(q):
        return "실행"
    if pc.APP_WORDS.search(q) and re.search("실행|열어|켜|띄워", q):
        return ""
    if re.search("기억|저장해|메모해|호칭|내이름|제이름", q):
        return "기억"
    return "상태" if pc.PC.search(q) else "대화"


def risk(tool, command):
    q = compact(command)
    if tool == "실행":
        return "승인 필요"
    if tool == "일정" and (
        re.search("등록|맞춰|설정|취소|삭제|변경|미뤄|멈춰|재개|켜줘|꺼줘|깨워|예약", q)
        or (sch.CLOCK.search(command) or sch.DURATION.search(command))
        and re.search("알려|알림|타이머", q)
    ):
        return "승인 필요"
    if tool == "기억" and re.search("기억해|저장|삭제|잊어|불러줘|수정|변경", q):
        return "승인 필요"
    return "조회"


def compound(text, route):
    """Cheap test that decides whether the planning model is worth a call."""
    q = compact(text)
    if "일정" in q and "등록" in q and DOC.search(q):
        return False  # The document handler already books a quoted date.
    if text.count("타이머") > 1 and len(sch.DURATION.findall(text)) > 1:
        return True
    parts = [p for p in JOIN.split(text) if p.strip()]
    if len(parts) < 2:
        return False
    # One status tool call already answers several metrics.
    return {kind_of(p, route) for p in parts} != {"상태"}


def propose(text):
    """Ask the local model for steps. The result is untrusted."""
    item = {
        "type": "object",
        "properties": {
            "id": {"type": "integer"},
            "tool": {"type": "string", "enum": list(TOOLS)},
            "command": {"type": "string"},
            "after": {"type": "array", "items": {"type": "integer"}},
        },
        "required": ["id", "tool", "command", "after"],
    }
    schema = {
        "type": "object",
        "properties": {"steps": {"type": "array", "maxItems": 6, "items": item}},
        "required": ["steps"],
    }
    prompt = (
        "한국어 복합 요청을 하나씩 실행할 수 있는 짧은 명령으로 나눈다. "
        "id는 1부터 순서대로. command는 원문의 숫자, 날짜, 시각, 이름을 그대로 쓰고 "
        "원문에 없는 정보를 만들지 않는다. "
        "tool: 상태=CPU·GPU·메모리·디스크·시각·실행 중 프로그램 조회, "
        "실행=허용된 프로그램 하나 열기, 일정=일정·알림·타이머 조회·등록·변경, "
        "문서=문서 검색·요약·비교·문서 속 정보, 기억=저장된 개인 기억, 대화=그 밖의 질문. "
        "앞 단계 결과가 필요하면 after에 그 id를 넣고, 앞 단계의 문서를 가리킬 때는 "
        "‘이 문서’라고 쓴다. 한 가지 요청이면 한 단계만 반환한다.\n"
        "예) 회의록을 찾아서 요약하고 다음 회의 날짜를 알려줘 → "
        "1 문서 ‘회의록 찾아줘’ [] / 2 문서 ‘이 문서 요약해줘’ [1] / "
        "3 문서 ‘이 문서에서 다음 회의 날짜를 알려줘’ [1]\n"
        "예) 회의록 두 개를 찾아서 비교해줘 → "
        "1 문서 ‘회의록 찾아줘’ [] / 2 문서 ‘이 문서들을 비교해줘’ [1]\n"
        "예) 계산기를 열고 메모리 상태를 알려줘 → "
        "1 실행 ‘계산기 실행해줘’ [] / 2 상태 ‘메모리 상태 알려줘’ []\n"
        "예) 25분 집중 타이머와 5분 휴식 타이머를 설정해줘 → "
        "1 일정 ‘25분 집중 타이머 설정해줘’ [] / 2 일정 ‘5분 휴식 타이머 설정해줘’ []"
    )
    response = httpx.post(
        pc.URL,
        json={
            "model": MODEL,
            "stream": False,
            "think": False,
            "format": schema,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": text[:400]},
            ],
            "options": {"num_ctx": 4096, "temperature": 0, "num_predict": 400},
        },
        trust_env=False,
        timeout=90,
    )
    return json.loads(response.raise_for_status().json()["message"]["content"])


def check(raw, text, route):
    """Return (steps, "") for a safe plan or ([], reason)."""
    steps = raw.get("steps") if isinstance(raw, dict) else None
    if not isinstance(steps, list) or not steps:
        return [], "계획 형식 오류"
    if len(steps) > MAX_STEPS:
        return [], f"작업이 너무 많습니다(최대 {MAX_STEPS}개)"
    flat = compact(text)
    digits = set(re.findall(r"\d+", text))
    result = []
    seen = set()
    for i, row in enumerate(steps, 1):
        if not isinstance(row, dict) or row.get("id") != i:
            return [], "단계 번호 오류"
        tool, command, after = row.get("tool"), row.get("command"), row.get("after")
        if tool not in TOOLS:
            return [], f"{i}단계 · 지원하지 않는 도구"
        if not isinstance(command, str) or not 2 <= len(command.strip()) <= 200:
            return [], f"{i}단계 · 명령 형식 오류"
        if (
            not isinstance(after, list)
            or len(set(after)) != len(after)
            or any(type(n) is not int or not 1 <= n < i for n in after)
        ):
            return [], f"{i}단계 · 순환 또는 잘못된 선행 작업"
        command = command.strip()
        q = compact(command)
        if SECRET.search(q) or BAD.search(command):
            return [], f"{i}단계 · 허용되지 않는 내용"
        if q in seen:
            return [], f"{i}단계 · 중복 작업"
        seen.add(q)
        if (
            set(re.findall(r"\d+", command)) - digits
            or any(compact(m[0]) not in flat for rx in WHEN for m in rx.finditer(command))
            # "설정" alone is also the verb of "타이머 설정해줘".
            or any(a not in flat for a in pc.APP_WORDS.findall(q) if a != "설정")
            or any(w not in flat for w in DANGER.findall(q))
        ):
            return [], f"{i}단계 · 원문에 없는 값"
        tools = {result[n - 1].tool for n in after}
        if "문서" in tools and "이 문서" not in command and "등록" not in q:
            command = "이 문서에서 " + command
        elif not any(s.tool == "문서" for s in result):
            command = re.sub(r"^이 문서에서\s*", "", command)  # nothing to point at
        apps = [
            k
            for k, alias in pc.ALIASES.items()
            if (m := re.search(alias, q)) and m[0] != "설정"
        ]
        if len(apps) == 1 and re.search("열|켜|실행|띄워|시작", q):
            command = NAMES[apps[0]] + " 실행해 줘"  # the one form the launcher accepts
        kind = kind_of(command, route)
        if not kind:
            return [], f"{i}단계 · 계획으로 실행할 수 없는 요청"
        result.append(Step(i, kind, command, tuple(after), risk(kind, command)))
    return result, ""


class Context:
    def __init__(self):
        self.clear()

    def clear(self):
        self.topics = {}
        self.order = []
        self.ask = None
        self.plan = None
        self.last = ("", "")  # shown text, text allowed for speech
        self.quotes = []
        self.selected = ""
        self.badge = ""

    # ---- bookkeeping -------------------------------------------------
    @property
    def current(self):
        return self.order[-1] if self.order else ""

    def expire(self, now):
        for kind in [k for k, t in self.topics.items() if now - t.at > TTL]:
            del self.topics[kind]
            self.order.remove(kind)
        if "문서" not in self.topics:
            self.quotes = []
        if self.ask and now - self.ask.at > ASK_TTL:
            self.ask = None
        if self.plan and now - self.plan.at > PLAN_TTL:
            self.finish(LATE)

    def note(self, kind, command, result, lib, agenda, request, now):
        """Remember what a finished command referred to, not its full source."""
        if kind not in TOOLS:
            return
        data = ()
        if kind == "문서":
            # An answer cites one file several times. It is still one document.
            data = tuple({h[0]: h for h in reversed(lib.hits)}.values())[::-1]
            self.quotes = re.findall(r"\[\d+\] ([^\n]+)\n“([^”]+)”", result)
            self.selected = lib.label(*data[0][:2]) if len(data) == 1 else ""
        elif kind == "일정":
            data = tuple(r.id for r in agenda.rows.values() if r.label() in result)
            if agenda.pending and agenda.pending.old:
                data = tuple(r.id for r in agenda.pending.old)
            if not data and kind in self.topics:
                data = self.topics[kind].data
        elif kind == "실행":
            old = self.topics.get(kind)
            if request:
                data = request.key
            elif old:
                data, command = old.data, old.command
            else:
                return
        self.topics[kind] = Topic(
            command[:300], "" if kind == "기억" else result[:KEEP], now, data
        )
        if kind in self.order:
            self.order.remove(kind)
        self.order.append(kind)

    def summary(self, request=None, pending=None):
        parts = ["주제 " + (self.current or "없음")]
        if self.selected and self.current == "문서":
            parts.append("선택 " + self.selected.split(" · ")[0][-40:])
        if self.plan:
            done = sum(s.state not in OPEN for s in self.plan.steps)
            parts.append(f"작업 {done}/{len(self.plan.steps)}")
        if self.ask:
            parts.append("추가 질문 대기")
        if request:
            parts.append(f"승인 대기 {pc.APPS[request.key]}")
        elif pending:
            parts.append("승인 대기 일정")
        return " · ".join(parts)

    def size(self):
        text = [t.command + t.result for t in self.topics.values()]
        text += [s.command + s.result for s in (self.plan.steps if self.plan else [])]
        return len("".join(text + list(self.last)).encode())

    # ---- plans -------------------------------------------------------
    def make_plan(self, text, route, now):
        """Returns a refusal, or "" after storing a plan (or deciding none is needed)."""
        try:
            raw = propose(text)
        except (httpx.HTTPError, KeyError, ValueError, TypeError):
            return (
                "로컬 Ollama 연결에 실패해 작업을 나누지 못했습니다. "
                "실행한 작업은 없습니다."
            )
        steps, why = check(raw, text, route)
        if why:
            return (
                f"복합 요청을 안전한 단계로 나누지 못했습니다({why}). "
                "한 가지씩 요청해 주세요. 실행한 작업은 없습니다."
            )
        if len(steps) > 1:
            self.plan = Plan(text, steps, now)
        return ""

    def outline(self):
        return f"작업 계획 · {len(self.plan.steps)}단계\n" + "\n".join(
            f"{s.id}. [{s.tool} · {s.risk}] {s.command}"
            + (f" (선행 {', '.join(map(str, s.after))})" if s.after else "")
            for s in self.plan.steps
        )

    def next_step(self):
        plan = self.plan
        if not plan:
            return None
        for step in plan.steps:
            if step.state != READY:
                continue
            states = [plan.steps[n - 1].state for n in step.after]
            if any(s in (FAIL, STOP, LATE, SKIP) for s in states):
                step.state = SKIP
            elif all(s == DONE for s in states):
                return step
        return None

    def runnable(self):
        plan = self.plan
        if not plan or any(s.state in (RUN, WAIT) for s in plan.steps):
            return False
        return bool(self.next_step()) or not any(s.state in OPEN for s in plan.steps)

    def bind(self, step, agenda):
        """Fill a step from an earlier result with local data only."""
        tools = {self.plan.steps[n - 1].tool for n in step.after}
        if step.tool == "문서" and tools == {"일정"}:
            ids = self.topics["일정"].data if "일정" in self.topics else ()
            titles = [agenda.rows[i].title for i in ids if i in agenda.rows]
            if not titles:
                return ""
            return titles[0] + " 관련 문서 찾아줘"
        return step.command

    def record(self, step, result, ticket):
        step.result = result[:KEEP]
        if ticket is not None:
            step.state = WAIT
            self.plan.ticket = ticket
        else:
            step.state = FAIL if FAILED.search(result) else DONE

    def waiting(self):
        if self.plan:
            return next((s for s in self.plan.steps if s.state == WAIT), None)
        return None

    def decided(self, state, ticket):
        """The outcome of the approval a step was waiting for."""
        step = self.waiting()
        if step and self.plan.ticket is ticket:
            step.state = state
            self.plan.ticket = None

    def applied(self, text):
        if self.plan:
            for step in self.plan.steps:
                if step.state == APPLY:
                    step.state = DONE if text.endswith("완료") else FAIL
                    step.result = (step.result + "\n" + text)[:KEEP]
                    return

    def sweep(self, live):
        """A waiting step whose ticket is gone was closed without a decision."""
        step = self.waiting()
        if step and not any(self.plan.ticket is t for t in live):
            self.decided(STOP, self.plan.ticket)

    def finish(self, state=STOP):
        """End the plan and describe exactly what did and did not happen."""
        plan, self.plan = self.plan, None
        if not plan:
            return ""
        for step in plan.steps:
            if step.state in OPEN:
                step.state = state
        done = sum(s.state == DONE for s in plan.steps)
        total = len(plan.steps)
        self.badge = (
            "전체 작업 완료"
            if done == total
            else "일부 작업 완료"
            if done
            else "작업 오류"
            if any(s.state == FAIL for s in plan.steps)
            else "작업 취소"
        )
        head = (
            f"요청한 작업 {total}개를 모두 완료했습니다."
            if done == total
            else f"작업 {total}개 중 {done}개만 완료했습니다. 나머지는 실행되지 않았습니다."
        )
        report = head + "\n" + "\n".join(
            f"{s.id}. {s.state} · {s.command}" for s in plan.steps
        )
        self.last = (report, self.badge + "입니다. 화면에서 확인하세요.")
        return report

    def report(self):
        plan = self.plan
        if not plan:
            return ""
        plan.rounds += 1
        if plan.rounds > 2 * len(plan.steps) + 3:
            return self.finish(FAIL)
        step = self.waiting()
        if step:
            return (
                f"{step.id}단계 승인 대기 · {step.command}\n"
                "화면에서 승인 또는 취소를 선택하세요. 승인 전에는 실행하지 않습니다."
            )
        if any(s.state in OPEN for s in plan.steps):
            return "승인한 변경을 적용하는 중입니다."
        return self.finish()

    def progress(self):
        if self.plan:
            return "진행 중인 작업\n" + "\n".join(
                f"{s.id}. {s.state} · {s.command}" for s in self.plan.steps
            )
        if self.ask:
            return "추가 정보를 기다리는 요청이 하나 있습니다."
        return "진행 중인 작업이 없습니다."

    def cancel(self):
        self.ask = None
        return self.finish(STOP)

    # ---- follow-ups --------------------------------------------------
    def resolve(self, text, now, lib, agenda, ticket=None):
        self.expire(now)
        self.badge = ""
        q = compact(text)
        if SECRET.search(q) or ticket is not None:
            self.ask = None
            return Outcome(text=text)
        text = lead(text) if sch.CLOCK.search(text) else text
        if RESET.fullmatch(q):
            self.clear()
            return Outcome(
                reply="현재 대화와 단기 맥락을 지웠습니다. "
                "장기 기억, 일정, 문서 색인은 그대로입니다.",
                reset=True,
            )
        if STOPWORK.fullmatch(q) and (self.plan or self.ask):
            report = self.cancel()
            return Outcome(
                reply="진행 중인 작업을 취소했습니다."
                + ("\n" + report if report else " 변경한 것은 없습니다.")
            )
        if PROGRESS.fullmatch(q):
            return Outcome(reply=self.progress(), quiet=True)
        if READ.fullmatch(q):
            if not self.last[1]:
                return Outcome(reply="읽어 드릴 직전 답변이 없습니다.")
            return Outcome(reply=self.last[1], speak=True)
        if AGAIN.fullmatch(q):
            return Outcome(
                reply=self.last[0] or "다시 보여 드릴 직전 결과가 없습니다.", quiet=True
            )
        if WHICH.fullmatch(q):
            return Outcome(reply=self.describe(lib, agenda), quiet=True)
        if BACK.fullmatch(q):
            return self.back(BACK.fullmatch(q)[1] or "", lib)
        if MORE.fullmatch(q) and self.plan:
            return Outcome(resume=True)
        if self.ask:
            ask, self.ask = self.ask, None
            done = self.answer(ask, text, now, lib, agenda)
            if done:
                return done
        if REDO.fullmatch(q):
            topic = self.topics.get(self.current)
            if not topic or not topic.command:
                return Outcome(reply="다시 실행할 직전 요청이 없습니다.")
            return Outcome(text=topic.command)
        found = self.refer(text, now, lib, agenda)
        if found:
            return found
        return self.complete(text, now)

    def complete(self, text, now):
        m = re.search(
            r"(?:을|를)?\s*등록하고\s*(?=(?:\d+\s*(?:분|시간|일)|하루)\s*전)", text
        )
        if m:
            text = lead(text[: m.start()] + " " + text[m.end() :])
        question = missing(text)
        if question:
            self.ask = Ask("일정", text, now)
            return Outcome(reply=question)
        return Outcome(text=text)

    def answer(self, ask, text, now, lib, agenda):
        q = compact(text)
        if QUIT.search(q) and len(q) <= 12:
            return Outcome(reply="요청을 취소했습니다. 변경한 것은 없습니다.")
        if ask.kind == "선택":
            n, _ = ordinal(text)
            return self.refer(ask.base + " " + text, now, lib, agenda) if n else None
        when, before = slots(text)
        if not when and not before and not re.fullmatch(
            r"(오전|오후|아침|저녁|밤|점심)(?:이야|이요|요|으로|입니다|에)?", q
        ):
            return None  # A new subject. The question is dropped.
        if ask.kind == "인용":
            return Outcome(reply=self.from_quote(*ask.base, text, now, agenda))
        return self.complete(merge(ask.base, text), now)

    def describe(self, lib, agenda):
        lines = ["현재 주제 · " + (self.current or "없음")]
        if "문서" in self.topics:
            hits = [h for h in self.topics["문서"].data if lib.valid(h[0])]
            lines.append(
                "문서 · " + (self.selected or f"검색 결과 {len(hits)}개")
                if hits
                else "문서 · 없음"
            )
        if "일정" in self.topics:
            rows = [
                agenda.rows[i].label()
                for i in self.topics["일정"].data
                if i in agenda.rows
            ]
            lines.append("일정 · " + (rows[0] if len(rows) == 1 else f"{len(rows)}건"))
        if "실행" in self.topics:
            lines.append("프로그램 · " + pc.APPS[self.topics["실행"].data])
        if self.plan or self.ask:
            lines.append(self.progress())
        return "\n".join(lines)

    def back(self, word, lib):
        kind = (
            "일정"
            if word == "일정"
            else "문서"
            if word and word not in ("주제", "얘기", "이야기")
            else (self.order[-2] if len(self.order) > 1 else "")
        )
        topic = self.topics.get(kind)
        if not topic:
            return Outcome(reply="돌아갈 이전 맥락이 없거나 만료되었습니다.")
        self.order.remove(kind)
        self.order.append(kind)
        if kind == "문서":
            lib.hits = list(topic.data)
            if not all(lib.valid(h[0]) for h in lib.hits):
                lib.hits = []
                return Outcome(reply="그 문서는 변경되었거나 삭제되어 다시 검색해야 합니다.")
        return Outcome(
            reply=f"{kind} 주제로 돌아왔습니다.\n{topic.result}".strip(), quiet=True
        )

    def refer(self, text, now, lib, agenda):
        q = compact(text)
        if re.search("기억|저장해|메모해|잊어", q):
            return None
        n, om = ordinal(text)
        doc, schd, app = REF_DOC.search(text), REF_SCH.search(text), REF_APP.search(text)
        thing = REF_ANY.search(text)
        style = STYLE.fullmatch(q)
        target = "문서" if doc else "일정" if schd else "실행" if app else ""
        if not target:
            if not (thing or om or style) or re.search("찾아|검색", q):
                return None
            target = self.current
            noun = om[5] if om else ""  # only the noun the number is attached to
            if noun in ("문서", "파일", "회의록", "보고서", "계획서") or (
                self.quotes and re.search("마감|날짜|기한|근거", q)
            ):
                target = "문서"
            elif noun in ("일정", "회의"):
                target = "일정"
        if target == "문서":
            return self.refer_doc(text, q, n, om, doc or thing, now, lib, agenda)
        if target == "일정":
            return self.refer_item(text, q, n, om, schd or thing, now, agenda)
        if target == "실행":
            key = self.topics["실행"].data if "실행" in self.topics else ""
            if not key:
                return Outcome(
                    reply="가리키는 프로그램을 찾지 못했습니다. 이름을 말씀해 주세요."
                )
            if re.search("실행|열어|켜|띄워|다시", q):
                return Outcome(text=NAMES[key] + " 실행해 줘")
            return None
        if target == "상태" and thing and re.search("다시|알려|보여|확인", q):
            return Outcome(text=self.topics["상태"].command)
        if not target and (om or (thing and re.search("열어|요약|취소|삭제|등록|실행", q))):
            return Outcome(
                reply="가리키는 대상을 찾지 못했습니다. "
                "문서, 일정, 프로그램 이름을 직접 말씀해 주세요."
            )
        return None

    def refer_doc(self, text, q, n, om, ref, now, lib, agenda):
        topic = self.topics.get("문서")
        hits = list(topic.data) if topic else []
        # One changed file makes every number of the old list unreliable.
        if not hits or not all(lib.valid(h[0]) for h in hits):
            return Outcome(
                reply="참조할 문서가 없거나 변경·삭제되었습니다. 문서를 다시 검색해 주세요."
            )
        if re.search("등록|추가", q) and (
            "일정" in q or re.search("마감|날짜|기한", q) or ref
        ):
            return self.pick_quote(text, n, now, agenda)
        names = "\n".join(
            f"[{i}] {lib.label(k, j)}" for i, (k, j, _) in enumerate(hits, 1)
        )
        hit = None
        if n == "recent":
            hit = max(hits, key=lambda h: lib.docs[h[0]]["stamp"][1])
        elif n == -1:
            hit = hits[-1]
        elif n:
            if n > len(hits):
                return Outcome(
                    reply=f"검색 결과는 {len(hits)}개입니다. "
                    f"1~{len(hits)}번에서 골라 주세요.\n{names}"
                )
            hit = hits[n - 1]
        elif len(hits) > 1 and not re.search("비교|차이|공통", q):
            self.ask = Ask("선택", text, now)
            return Outcome(
                reply=f"검색한 문서가 {len(hits)}개 있습니다. 어떤 문서를 말씀하시나요?\n"
                f"{names}\n‘두 번째’처럼 번호로 답해 주세요."
            )
        lib.hits = [hit] if hit else hits
        self.selected = lib.label(*lib.hits[0][:2]) if len(lib.hits) == 1 else ""
        self.order.remove("문서")
        self.order.append("문서")
        if re.search("열어|열기|띄워", q):
            return Outcome(
                reply="선택한 문서를 문서 관리에서 엽니다. "
                "열기 승인은 그 화면에서 확인하세요.\n" + self.selected,
                open=True,
            )
        if om:
            text = swap(text, om, "")
            ref = REF_DOC.search(text) or REF_ANY.search(text)
        text = swap(text, ref, "이 문서") if ref else "이 문서 " + text
        return Outcome(text=text, kind="문서")

    def pick_quote(self, text, n, now, agenda):
        quotes = self.quotes
        if not quotes:
            return Outcome(
                reply="일정으로 옮길 문서 근거가 없습니다. 먼저 문서에서 날짜를 조회하세요."
            )
        if n in (-1, "recent"):
            n = len(quotes)
        if not n and len(quotes) > 1:
            self.ask = Ask("선택", text, now)
            return Outcome(
                reply=f"근거가 {len(quotes)}개 있습니다. 어느 것을 등록할까요?\n"
                + "\n".join(f"[{i}] {s[1][:80]}" for i, s in enumerate(quotes, 1))
            )
        if n > len(quotes):
            return Outcome(reply=f"근거는 {len(quotes)}개입니다. 번호를 다시 골라 주세요.")
        source, quote = quotes[(n or 1) - 1]
        if not sch.CLOCK.search(text) and len(sch.CLOCK.findall(quote)) != 1:
            dates = sch.DATE.findall(quote)
            if len(dates) != 1 or not dates[0][1]:
                return Outcome(
                    reply="선택한 근거에서 월과 일이 있는 날짜 하나를 확인하지 못했습니다. "
                    "일정 관리에서 직접 입력하세요."
                )
            self.ask = Ask("인용", (source, quote), now)
            return Outcome(
                reply=f"{sch.DATE.search(quote)[0]} · 몇 시로 등록할까요? "
                "오전·오후와 사전 알림을 함께 말할 수 있습니다."
            )
        return Outcome(reply=self.from_quote(source, quote, text, now, agenda))

    def from_quote(self, source, quote, text, now, agenda):
        """The date must come from the quoted source, the time from it or the user."""
        dates = sch.DATE.findall(quote)
        if SECRET.search(compact(quote)) or len(dates) != 1 or not dates[0][1]:
            return (
                "선택한 근거에서 월과 일이 있는 날짜 하나를 확인하지 못했습니다. "
                "일정 관리에서 직접 입력하세요."
            )
        when, before = slots(text)
        clock = sch.CLOCK.search(when) or (
            sch.CLOCK.search(quote) if len(sch.CLOCK.findall(quote)) == 1 else None
        )
        if not clock:
            return "등록할 시각을 확인하지 못했습니다. 오전·오후와 시각을 말씀해 주세요."
        try:
            item = sch.parse(
                f"{sch.DATE.search(quote)[0]} {clock[0]} 알림 {before}".strip(), now
            )
        except (ValueError, OSError, OverflowError) as exc:
            return str(exc) if isinstance(exc, ValueError) else "날짜를 확인해 주세요."
        return agenda.propose(
            "등록",
            new=replace(item, title="문서 일정", origin=source + "\n" + quote[:260]),
        )

    def refer_item(self, text, q, n, om, ref, now, agenda):
        if "방금" in q and not n:
            return None  # The schedule handler already knows the last created item.
        topic = self.topics.get("일정")
        ids = [i for i in topic.data if i in agenda.rows] if topic else []
        if not ids and agenda.last_id in agenda.rows:
            ids = [agenda.last_id]
        if not ids and not topic and re.search(r"(?:^|\s)이\s*일정", text):
            return None  # The schedule handler answers this form itself.
        if not ids:
            return Outcome(
                reply="가리키는 일정을 찾지 못했습니다. 이미 삭제되었거나 맥락이 "
                "만료되었습니다. 일정을 다시 조회해 주세요."
            )
        if n in (-1, "recent"):
            n = len(ids)
        if n > len(ids):
            return Outcome(reply=f"일정은 {len(ids)}건입니다. 번호를 다시 골라 주세요.")
        if not n and len(ids) > 1:
            self.ask = Ask("선택", text, now)
            return Outcome(
                reply=f"일정이 {len(ids)}건 있습니다. 어느 일정을 말씀하시나요?\n"
                + "\n".join(
                    f"[{i}] {agenda.rows[k].label()}" for i, k in enumerate(ids, 1)
                )
            )
        row = agenda.rows[ids[(n or 1) - 1]]
        change = re.search("변경|수정|바꿔|미뤄", q)
        if not row.active and (change or re.search("취소|중지|멈춰", q)):
            return Outcome(reply="이미 종료되었거나 취소된 일정입니다. " + row.label())
        agenda.last_id = row.id
        if om:
            text = swap(text, om, "")
            ref = REF_SCH.search(text) or REF_ANY.search(text)
        text = swap(text, ref, "방금 일정") if ref else "방금 일정 " + text
        clock = sch.CLOCK.search(text)
        if change and not clock and not re.search("다음주|분전", compact(text)):
            self.ask = Ask("일정", text, now)
            return Outcome(reply="어떻게 바꿀까요? 예: ‘오후 4시’")
        if change and clock and not any(
            rx.search(text) for rx in (sch.DATE, sch.REL, sch.WEEK)
        ):
            day = datetime.fromtimestamp(row.start)
            text = f"{day.month}월 {day.day}일 {text}"
        return Outcome(text=text, kind="일정")
