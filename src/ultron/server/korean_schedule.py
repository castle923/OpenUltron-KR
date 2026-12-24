"""Local wall-clock schedules and monotonic timers for the Korean desktop."""

import calendar
import json
import os
import queue
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import win32api
import win32crypt

from ultron.server.korean import MODEL
from ultron.server.korean_config import OPTIONS
from ultron.server.korean_memory import SECRET, compact

STORE = Path(os.environ["LOCALAPPDATA"]) / "OpenUltron-KR" / "schedule.dpapi"
DAYS = "월화수목금토일"
REPEATS = ("한 번", "매일", "평일", "주말", "매주", "매월", "월말")
NUM = {
    "한": 1,
    "하나": 1,
    "두": 2,
    "세": 3,
    "네": 4,
    "다섯": 5,
    "여섯": 6,
    "일곱": 7,
    "여덟": 8,
    "아홉": 9,
    "열": 10,
    "열한": 11,
    "열두": 12,
}
NUMBER = r"(?:\d+|" + "|".join(sorted(NUM, key=len, reverse=True)) + ")"
DURATION = re.compile(rf"({NUMBER})\s*(시간(?:\s*반)?|분|초)")
CLOCK = re.compile(
    rf"(오전|오후|아침|저녁|밤|점심)?\s*({NUMBER})\s*(?:시(?!간)(?:\s*(반|\d+\s*분))?|:(\d{{2}}))|정오|자정"
)
DATE = re.compile(r"(?:(\d{4})년\s*)?(?:(\d{1,2})월\s*)?(\d{1,2})일(?!정)")
WEEK = re.compile(r"([월화수목금토일])요일")
REL = re.compile(
    r"오늘|내일|모레|이번\s*주|다음\s*주|다음\s*달|매일|매주|매월|매달|평일|주말"
)
MARK = re.compile(r"일정|알림|알람|타이머|리마인더|다시시작해줘|방해금지")
ERROR = "일정 저장소 오류 · 기존 파일을 유지합니다. 접근 권한과 파일을 확인하세요."


def number(s):
    return NUM[s] if s in NUM else int(s)


def stamp(dt):
    # Windows local civil time. Reject missing and ambiguous DST wall times.
    a = dt.replace(fold=0).timestamp()
    if datetime.fromtimestamp(a) != dt or dt.replace(fold=1).timestamp() != a:
        raise ValueError("시간대 전환과 겹치는 시각입니다. 다른 시각을 입력하세요.")
    return a


def show(ts):
    dt = datetime.fromtimestamp(ts)
    return f"{dt:%Y-%m-%d} ({DAYS[dt.weekday()]}) {dt:%H:%M:%S}"


def next_month(dt):
    return dt.replace(year=dt.year + (dt.month == 12), month=dt.month % 12 + 1, day=1)


def following(dt, rule, day):
    if rule in ("매월", "월말"):
        while True:
            dt = next_month(dt)
            end = calendar.monthrange(dt.year, dt.month)[1]
            if rule == "월말" or day <= end:
                return dt.replace(day=end if rule == "월말" else day)
    dt += timedelta(days=7 if rule == "매주" else 1)
    while (rule == "평일" and dt.weekday() >= 5) or (
        rule == "주말" and dt.weekday() < 5
    ):
        dt += timedelta(days=1)
    return dt


def duration(text):
    seconds = 0
    for n, u in DURATION.findall(text):
        seconds += number(n) * {"시": 3600, "분": 60, "초": 1}[u[0]] + (
            1800 if "반" in u else 0
        )
    return seconds


@dataclass(frozen=True)
class Item:
    id: str
    title: str
    start: float
    rule: str = "한 번"
    seconds: int = 0
    paused: float | None = None
    active: bool = True
    advance: int = 0
    length: int = 0
    until: float = 0
    count: int = 0
    last: float = 0
    unread: bool = False
    missed: bool = False
    snooze: float = 0
    note: str = ""
    zone: str = "Windows 현지"
    task: str = "알림"
    origin: str = ""

    @property
    def due(self):
        return self.start - self.advance

    def label(self):
        tag = "타이머" if self.seconds else self.rule
        if self.paused is not None:
            tag = f"일시 정지 {self.paused:.0f}초"
        elif not self.active:
            tag = "종료"
        if self.snooze:
            tag = "다시 알림 " + show(self.snooze)
        return f"{show(self.start)} · {tag} · {self.title}"


def make(title, start, **options):
    if (
        not title.strip()
        or len(title) > 160
        or SECRET.search(compact(title + " " + options.get("note", "")))
    ):
        raise ValueError(
            "제목과 내용에서 민감정보를 빼고 제목은 160자 이내로 입력하세요."
        )
    item = Item(uuid.uuid4().hex, title.strip(), start, zone=time.tzname[0], **options)
    if (
        item.rule not in REPEATS
        or min(item.advance, item.count, item.length, item.seconds) < 0
        or item.until
        and item.until < start
    ):
        raise ValueError("반복 조건 또는 시간이 올바르지 않습니다.")
    return item


def parse(text, now):
    q = compact(text)
    dt = datetime.fromtimestamp(now).replace(microsecond=0, second=0)
    if (
        len(CLOCK.findall(text)) > 1
        or len(DATE.findall(text)) > 1
        or len(set(re.findall("오늘|내일|모레", q))) > 1
        and "오늘일정" not in q
    ):
        raise ValueError(
            "한 번에 한 날짜와 시각만 지정하세요. 종료 시각은 일정 관리에서 입력하세요."
        )
    title = text
    rule = next((r for r in REPEATS[1:] if r in q), "한 번")
    if "매달" in q:
        rule = "매월"
    if "마지막날" in q or "월말" in q:
        rule = "월말"
    advance = OPTIONS["lead"] * 60
    before = re.search(r"(\d+)\s*분\s*전", text)
    if before:
        advance = int(before[1]) * 60
        text = text[: before.start()]
    relative = re.search(r"(?:시간반|시간|분|초)(?:뒤|후)", q) or "타이머" in q
    if relative and DURATION.search(text):
        if (
            CLOCK.search(text)
            or DATE.search(text)
            or REL.search(text)
            and "오늘일정" not in q
        ):
            raise ValueError("타이머 지속 시간과 날짜·시각은 따로 지정하세요.")
        advance = 0
        secs = duration(text)
        if not 0 < secs <= 31536000 or rule != "한 번" or re.search(r"[-.]\d", text):
            raise ValueError("1초부터 365일까지의 단일 타이머를 지정하세요.")
        title = DURATION.sub(" ", text)
        title = re.sub(r"타이머|(?:뒤|후)에?|맞춰|시작|설정", " ", title)
        start = now + secs
    else:
        secs = 0
        m = CLOCK.search(text)
        if not m:
            raise ValueError("날짜와 오전·오후를 포함한 정확한 시각을 알려 주세요.")
        if m[2]:
            phase = m[1]
            h = number(m[2])
            minute = 30 if m[3] == "반" else int((m[3] or m[4] or "0").split("분")[0])
            if phase:
                if not 1 <= h <= 12:
                    raise ValueError("오전·오후는 1~12시로 입력하세요.")
                h = h % 12 + (
                    12
                    if phase in ("오후", "저녁", "점심") or phase == "밤" and h != 12
                    else 0
                )
            elif 1 <= h <= 12 and not m[4]:
                raise ValueError("오전 또는 오후를 지정하세요.")
        else:
            h, minute = (12 if m[0] == "정오" else 0), 0
        date = DATE.search(text)
        week = WEEK.search(text)
        if rule == "매주" and not week or rule == "매월" and not date:
            raise ValueError("반복할 요일이나 날짜를 지정하세요.")
        if ("다음주" in q or "이번주" in q) and not week:
            raise ValueError("요일을 지정하세요.")
        try:
            dt = dt.replace(hour=h, minute=minute)
            if "다음달" in q:
                if not date and rule != "월말":
                    raise ValueError
                dt = next_month(dt)
            if date:
                year, month, day = date.groups()
                if (
                    rule == "매월"
                    and int(day) <= 31
                    and int(day) > calendar.monthrange(dt.year, dt.month)[1]
                ):
                    dt = next_month(dt)
                dt = dt.replace(
                    year=int(year or dt.year),
                    month=int(month or dt.month),
                    day=int(day),
                )
            elif rule == "월말":
                dt = dt.replace(day=calendar.monthrange(dt.year, dt.month)[1])
            elif week:
                offset = DAYS.index(week[1]) - dt.weekday()
                if "다음주" in q:
                    offset += 7
                elif "이번주" not in q:
                    offset %= 7
                dt += timedelta(days=offset)
            elif "내일" in q:
                dt += timedelta(days=1)
            elif "모레" in q:
                dt += timedelta(days=2)
        except (OverflowError, ValueError):
            raise ValueError("유효한 날짜와 시각을 지정하세요.") from None
        if rule == "평일" and dt.weekday() >= 5 or rule == "주말" and dt.weekday() < 5:
            dt = following(dt, rule, dt.day)
        start = stamp(dt)
        if start - advance <= now and rule != "한 번":
            start = stamp(following(dt, rule, dt.day))
        if start - advance <= now:
            raise ValueError("이미 지난 시각입니다. 미래 날짜와 시각을 지정하세요.")
        title = text[: m.start()] + " " + text[m.end() :]
        title = REL.sub(" ", DATE.sub(" ", WEEK.sub(" ", title)))
        title = re.sub(r"마지막\s*날|월말", "", title)
    title = re.sub(
        r"^\s*에\s*|(?:이?라고|[이가]?\s*있다고|하라고|할\s*시간이라고)?\s*(?:일정\s*)?(?:등록|알려|기억|맞춰|해\s*줘|줘|주세요).*?$",
        "",
        title,
    ).strip(" .,!?")
    title = re.sub(r"\s+", " ", title).strip()
    if not title:
        title = "타이머" if secs else "알림"
    task = (
        "오늘 일정"
        if "오늘일정" in q
        else "시스템 상태"
        if re.search("시스템상태|cpu상태|gpu상태|ram상태", q)
        else "알림"
    )
    if task != "알림":
        title = task
    return make(title, start, rule=rule, seconds=secs, advance=advance, task=task)


def intent(text):
    """The model may identify an action and quote a title, never supply a deadline."""
    choices = ["등록", "조회", "수정", "삭제", "일시정지", "재개", "기타"]
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": choices},
            "title": {"type": "string"},
        },
        "required": ["action", "title"],
    }
    try:
        response = httpx.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": MODEL,
                "stream": False,
                "think": False,
                "format": schema,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "한국어 일정과 타이머 의도를 분류하세요. "
                            "title은 원문 속 할 일 명사만, 없으면 빈 문자열. "
                            "오늘 일정 보여 줘 = 조회. 타이머 얼마나 남았어 = 조회. "
                            "매일 오후 2시 회의 알려 줘 = 등록, 회의. 취소 = 삭제. "
                            "멈춰 = 일시정지. 다시 시작 = 재개. 시간 변경 = 수정."
                        ),
                    },
                    {"role": "user", "content": text},
                ],
                "options": {"num_ctx": 4096, "temperature": 0, "num_predict": 90},
            },
            trust_env=False,
            timeout=12,
        )
        result = json.loads(response.raise_for_status().json()["message"]["content"])
        title = result["title"]
        return result["action"], title if isinstance(
            title, str
        ) and title in text else ""
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return "기타", ""


@dataclass(frozen=True, eq=False)
class Change:
    action: str
    old: tuple
    new: Item | None
    deadline: float


def matches(text):
    q = compact(text)
    return bool(
        MARK.search(q)
        or re.search(
            r"(?:내일|모레|다음주).*회의.*기억|미뤄|회의.*변경|다음회의\d+분전", q
        )
        or (
            (
                CLOCK.search(q)
                or DURATION.search(q)
                or DATE.search(q)
                or REL.search(q)
                and re.search("등록|변경|깨워|예약|실행|켜줘|열어|마지막날", q)
            )
            and re.search("알려|등록|기억해|변경|깨워|예약|실행|켜줘|열어", q)
            and not re.search("오늘몇|현재시간|지금몇|오늘날짜", q)
        )
    )


def advance(row, now):
    """Coalesce overdue occurrences. Commit the next occurrence before notifying."""
    row = replace(row, unread=True, missed=now - row.due > 5, last=now, snooze=0)
    if row.rule == "한 번":
        return replace(row, active=False)
    dt = datetime.fromtimestamp(row.start)
    left = row.count
    while True:
        if left == 1:
            return replace(row, active=False, count=1)
        left = max(0, left - 1)
        dt = following(dt, row.rule, dt.day)
        try:
            ts = stamp(dt)
        except ValueError:
            continue
        if row.until and ts > row.until:
            return replace(row, active=False)
        if ts - row.advance > now:
            return replace(row, start=ts, count=left)


def filter_rows(rows, query, now):
    q = compact(query)
    today = datetime.fromtimestamp(now).date()
    monday = today - timedelta(days=today.weekday())

    def match(r):
        d = datetime.fromtimestamp(r.start).date()
        if "타이머" in q and not r.seconds:
            return False
        if "반복" in q and r.rule == "한 번":
            return False
        if "오늘" in q and d != today:
            return False
        if "내일" in q and d != today + timedelta(days=1):
            return False
        if "모레" in q and d != today + timedelta(days=2):
            return False
        if "이번주" in q and not 0 <= (d - monday).days < 7:
            return False
        if "다음주" in q and not 7 <= (d - monday).days < 14:
            return False
        if "이번달" in q and (d.year, d.month) != (today.year, today.month):
            return False
        if "회의" in q and "회의" not in r.title:
            return False
        if "놓친" in q:
            return r.unread and r.missed
        if "미확인" in q:
            return r.unread
        if "지난" in q:
            return bool(r.last)
        if "예정" in q or "가까운" in q:
            return r.active
        return True

    items = sorted((r for r in rows if match(r)), key=lambda r: r.start)
    return items[:1] if "가까운" in q else items


class Agenda:
    def __init__(self, path=None):
        self.path = STORE if path is None else Path(path)
        self.rows = {}
        self.settings = {"알림": True, "음성 알림": False, "방해 금지": False}
        self.pending = None
        self.error = ""
        self.deadlines = {}
        self.jobs = queue.Queue()
        self.thread = None
        self.metrics = None
        self.closed = False
        self.last_id = None
        try:
            if self.path.exists():
                data = json.loads(
                    win32crypt.CryptUnprotectData(
                        self.path.read_bytes(), None, None, None, 1
                    )[1]
                )
                if (
                    data["version"] != 1
                    or data["settings"].keys() != self.settings.keys()
                ):
                    raise ValueError
                rows = [Item(**r) for r in data["items"]]
                if any(
                    r.rule not in REPEATS or not r.start > 0 or not r.id for r in rows
                ):
                    raise ValueError
                self.rows = {r.id: r for r in rows}
                self.settings = data["settings"]
                self.reset_deadlines(time.time(), time.monotonic())
        except Exception:
            self.error = ERROR

    def reset_deadlines(self, now, mono):
        self.deadlines = {
            r.id: mono + r.due - now
            for r in self.rows.values()
            if r.seconds and r.active and r.paused is None
        }

    def save(self, rows, settings=None):
        if self.error:
            raise ValueError(ERROR)
        settings = settings or self.settings
        data = json.dumps(
            dict(version=1, settings=settings, items=[vars(r) for r in rows.values()]),
            ensure_ascii=False,
        ).encode()
        blob = win32crypt.CryptProtectData(
            data, "OpenUltron-KR schedule", None, None, None, 1
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
            f.write(blob)
        try:
            os.replace(f.name, self.path)
        finally:
            Path(f.name).unlink(missing_ok=True)
        self.rows, self.settings = rows, settings

    def left(self, r):
        if r.paused is not None:
            return r.paused
        return max(
            0,
            self.deadlines.get(r.id, time.monotonic() + r.due - time.time())
            - time.monotonic(),
        )

    def propose(self, action, old=(), new=None):
        self.pending = None
        if self.error:
            return self.error
        if new:
            if new.due <= time.time():
                return "알림 시각이 이미 지났습니다."
            for r in self.rows.values():
                if (
                    r.active
                    and r not in old
                    and compact(r.title) == compact(new.title)
                    and (
                        int(r.start) == int(new.start)
                        or new.seconds
                        and r.seconds == new.seconds
                    )
                ):
                    return "같은 일정 또는 타이머가 이미 있습니다."
        if not old and not new and action not in self.settings:
            return "대상을 선택하세요."
        self.pending = Change(action, tuple(old), new, time.monotonic() + 30)
        if OPTIONS["approve"]:  # the owner's setting: applied without the question
            self.decide(self.pending, True)
            return "일정 변경을 적용합니다."
        return "일정 변경 대기 · 30초 안에 화면에서 확인하세요."

    def decide(self, ticket, yes):
        if not ticket or self.pending is not ticket:
            return False
        self.pending = None
        if not yes or time.monotonic() >= ticket.deadline or self.closed:
            return False
        self.jobs.put(ticket)
        return True

    def apply(self, t):
        now = time.time()
        mono = time.monotonic()
        if time.monotonic() >= t.deadline or any(
            self.rows.get(r.id) != r for r in t.old
        ):
            return "요청이 만료되었거나 대상이 변경됐습니다."
        if t.action in self.settings:
            self.save(
                self.rows, {**self.settings, t.action: not self.settings[t.action]}
            )
            return t.action + (" 켜짐" if self.settings[t.action] else " 꺼짐")
        rows = self.rows.copy()
        for r in t.old:
            if t.action == "일시 정지":
                if (
                    not r.active
                    or not r.seconds
                    or r.paused is not None
                    or self.left(r) <= 0
                ):
                    return "정지할 수 없습니다."
                rows[r.id] = replace(r, paused=self.left(r))
            elif t.action == "재개":
                if not r.active or r.paused is None:
                    return "정지된 타이머를 선택하세요."
                rows[r.id] = replace(r, start=now + r.paused, paused=None)
            elif t.action == "중지":
                rows[r.id] = replace(r, active=False, snooze=0, paused=None)
            elif t.action in ("확인", "5분", "10분", f"{OPTIONS['snooze']}분"):
                rows[r.id] = replace(
                    r,
                    unread=False,
                    missed=False,
                    snooze=now + int(t.action[:-1]) * 60 if t.action != "확인" else 0,
                )
            elif t.action in ("삭제", "전체 삭제", "타이머 취소", "수정"):
                del rows[r.id]
            else:
                return "지원하지 않는 변경입니다."
        if t.new:
            if any(
                r.active
                and compact(r.title) == compact(t.new.title)
                and (
                    int(r.start) == int(t.new.start)
                    or t.new.seconds
                    and t.new.seconds == r.seconds
                )
                for r in rows.values()
            ):
                return "같은 일정 또는 타이머가 이미 있습니다."
            if t.new.due <= now:
                return "승인 중 알림 시각이 지났습니다. 다시 요청하세요."
            rows[t.new.id] = t.new
        self.save(rows)
        for r in t.old:
            if r.id not in rows or t.action in ("일시 정지", "중지"):
                self.deadlines.pop(r.id, None)
            if t.action == "재개":
                self.deadlines[r.id] = mono + r.paused
        if t.new:
            self.last_id = t.new.id
            if t.new.seconds:
                self.deadlines[t.new.id] = mono + t.new.due - now
        return t.action + " 완료"

    def tick(self, now, mono):
        changes = {}
        alerts = []
        wait = 10
        for r in self.rows.values():
            delta = (
                self.deadlines[r.id] - mono if r.id in self.deadlines else r.due - now
            )
            if r.active and r.paused is None:
                wait = min(wait, delta)
                if r.seconds and abs(r.due - now - delta) > 1:
                    r = replace(r, start=now + delta)
                    changes[r.id] = r
                if delta <= 0:
                    changes[r.id] = advance(r, now)
                    alerts.append(changes[r.id])
                    continue
            if r.snooze:
                wait = min(wait, r.snooze - now)
                if r.snooze <= now:
                    changes[r.id] = replace(
                        r, snooze=0, last=now, unread=True, missed=now - r.snooze > 5
                    )
                    alerts.append(changes[r.id])
        if alerts and (not self.settings["알림"] or self.settings["방해 금지"]):
            alerts = [replace(r, missed=True) for r in alerts]
            changes.update({r.id: r for r in alerts})
        if changes:
            self.save({**self.rows, **changes})
            for r in alerts:
                self.deadlines.pop(r.id, None)
        return alerts, max(0.02, wait)

    def start(self, emit):
        def measure():
            from ultron.server.korean_pc import status

            emit(("metrics", status(["cpu", "ram", "gpu"])))

        def run():
            zone = time.tzname[0]
            if any(
                not r.seconds and r.active and r.zone != zone
                for r in self.rows.values()
            ):
                emit(
                    (
                        "schedule",
                        "등록 시간대가 다릅니다. 현지 시각과 반복 조건을 확인하세요.",
                    )
                )
            while not self.closed:
                try:
                    if self.error:
                        emit(("schedule", self.error))
                        return
                    if self.rows and win32api.GetTimeZoneInformation()[1][1] != zone:
                        emit(
                            (
                                "schedule",
                                "시간대 변경 · 재시작 후 반복 시각을 확인하세요.",
                            )
                        )
                        zone = win32api.GetTimeZoneInformation()[1][1]
                    rows, delay = self.tick(time.time(), time.monotonic())
                    if rows:
                        emit(("alarm", rows))
                        if (
                            self.settings["알림"]
                            and not self.settings["방해 금지"]
                            and any(
                                r.task == "시스템 상태" and not r.missed for r in rows
                            )
                        ):
                            if not self.metrics or not self.metrics.is_alive():
                                self.metrics = threading.Thread(
                                    target=measure, name="KR metrics", daemon=True
                                )
                                self.metrics.start()
                    try:
                        job = self.jobs.get(timeout=delay if self.rows else None)
                    except queue.Empty:
                        continue
                    if job is None:
                        return
                    result = self.apply(job)
                    emit(("schedule", result))
                except Exception:
                    self.error = ERROR
                    emit(("schedule", ERROR))
                    return

        self.thread = threading.Thread(target=run, name="KR schedule", daemon=True)
        self.thread.start()

    def close(self):
        self.closed = True
        self.pending = None
        self.jobs.put(None)
        if self.thread:
            self.thread.join(timeout=3)
        if self.metrics:
            self.metrics.join(timeout=6)

    def handle(self, text, now):
        self.pending = None
        q = compact(text)
        if self.error:
            return self.error
        if SECRET.search(q):
            return "민감정보가 포함된 일정은 처리하지 않습니다."
        if re.search("하지마|말아줘|등록하지|취소하지", q):
            return "일정을 변경하지 않았습니다."
        rows = list(self.rows.values())
        for setting in ("방해 금지", "음성 알림", "알림"):
            if q.startswith(compact(setting)) and re.fullmatch(
                compact(setting) + r"(?:을|를)?(?:켜줘|꺼줘)", q
            ):
                if self.settings[setting] == ("켜" in q):
                    return "이미 적용된 설정입니다."
                return self.propose(setting)
        if re.search(r"(?:내일|모레|다음주).*회의.*기억", q) and not CLOCK.search(text):
            return "회의 날짜와 정확한 시각을 말씀하세요. 저장하지 않았습니다."
        if "모든일정" in q and re.search("삭제|취소", q):
            return self.propose("전체 삭제", rows)
        if "모든타이머" in q and "취소" in q:
            return self.propose(
                "타이머 취소", [r for r in rows if r.seconds and r.active]
            )
        if "타이머" in q or "다시시작" in q:
            rows = [r for r in rows if r.seconds and r.active]
        if "방금" in q:
            rows = [r for r in rows if r.id == self.last_id]
        if "내일" in q:
            rows = filter_rows(rows, "내일", now)
        elif "오늘" in q:
            rows = filter_rows(rows, "오늘", now)
        if "매일" in q:
            rows = [r for r in rows if r.rule == "매일"]
        named = [
            r
            for r in rows
            if compact(r.title) in q and r.title not in ("알림", "타이머")
        ]
        if named:
            rows = named
        action = next(
            (
                a
                for p, a in [
                    ("멈춰|정지", "일시 정지"),
                    ("재개|다시시작", "재개"),
                    ("삭제|취소", "삭제"),
                    ("중지", "중지"),
                    ("변경|수정|미뤄|분전", "수정"),
                ]
                if re.search(p, q)
            ),
            None,
        )
        if action and not ("분전" in q and CLOCK.search(text)):
            if (
                not named
                and "타이머" in q
                and not q.startswith(("타이머", "방금", "이타이머", "현재타이머"))
            ):
                return "타이머 이름을 확인하거나 일정 관리에서 선택하세요."
            if "회의" in q:
                rows = [r for r in rows if "회의" in r.title]
            if "다음회의" in q:
                rows = sorted(
                    [r for r in rows if "회의" in r.title and r.start > now],
                    key=lambda r: r.start,
                )[:1]
            if len(rows) != 1:
                return "일정 관리에서 대상 한 개를 선택하세요."
            r = rows[0]
            if action != "수정":
                return self.propose(action, [r])
            if r.rule != "한 번":
                return "반복 일정은 관리 화면에서 남은 전체 일정을 수정하세요."
            if m := re.search(r"(\d+)분전", q):
                new = replace(r, advance=int(m[1]) * 60)
            elif "다음주" in q and not WEEK.search(q):
                new = replace(
                    r, start=stamp(datetime.fromtimestamp(r.start) + timedelta(days=7))
                )
            else:
                try:
                    new = replace(r, start=parse(text, now).start)
                except ValueError as exc:
                    return str(exc)
            return self.propose("수정", [r], new)
        creating = (
            CLOCK.search(text)
            or DURATION.search(text)
            or re.search("등록해|마지막날|예약해|깨워", q)
        )
        if (
            not creating
            and re.search("실행|켜줘|열어|등록|깨워", q)
            and "등록된" not in q
        ):
            return (
                "날짜와 정확한 알림 시각을 지정하세요. 실행은 별도 승인이 필요합니다."
            )
        if not creating:
            found = filter_rows(rows, q, now)
            if not found:
                return "해당 일정이 없습니다."
            return "\n".join(
                r.label() + (f" · 남은 시간 {self.left(r):.0f}초" if r.seconds else "")
                for r in found[:20]
            )
        try:
            item = parse(text, now)
        except (ValueError, OverflowError, OSError) as exc:
            return (
                str(exc)
                if isinstance(exc, ValueError)
                else "유효한 날짜와 시간을 지정하세요."
            )
        # A short countdown must not wait for a cold model to load.
        if not item.seconds or item.seconds >= 60:
            kind, title = intent(text)
            if (
                kind == "등록"
                and title
                and len(title) <= 160
                and item.title in ("알림", "타이머")
            ):
                item = replace(item, title=title)
        return self.propose("등록", new=item)

    def from_document(self, result, now):
        self.pending = None
        # Only parse a single explicit date/time from a validated quote.
        quotes = re.findall(r"\[\d+\] ([^\n]+)\n“([^”]+)”", result)
        if len(quotes) != 1:
            return "원문에서 날짜 하나와 시각을 직접 확인해 주세요."
        source, quote = quotes[0]
        if (
            SECRET.search(compact(quote))
            or len(DATE.findall(quote)) != 1
            or len(CLOCK.findall(quote)) != 1
        ):
            return "월, 일, 시각이 하나씩 있는 원문을 확인하세요."
        date = DATE.search(quote)
        if not date[2]:
            return "월을 확인해 주세요."
        try:
            item = parse(date[0] + " " + CLOCK.search(quote)[0], now)
        except (ValueError, OSError, OverflowError):
            return "문서 날짜와 시각을 직접 확인해 주세요."
        return self.propose(
            "등록",
            new=replace(item, title="문서 일정", origin=source + "\n" + quote[:260]),
        )
