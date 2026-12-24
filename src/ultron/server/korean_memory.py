"""Local interactive memory. A change is committed by a screen decision, or at once
when the owner has switched approvals off in the settings."""

import calendar
import json
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import win32crypt

from ultron.server.korean_config import OPTIONS

DB = Path(os.environ["LOCALAPPDATA"]) / "OpenUltron-KR" / "memory.sqlite3"
FIELDS = {
    "이름": r"(?:내|제|나의|저의)\s*이름|사용자\s*이름",
    "호칭": r"호칭|나를|저를|뭐라고\s*부르",
    "프로젝트 메모": r"프로젝트\s*(?:메모|참고)",
    "프로젝트": r"프로젝트",
    "그래픽카드": r"그래픽\s*카드|gpu|지피유",
    "CPU": r"cpu|프로세서|씨피유",
    "RAM": r"메모리|(?<!그)램|\bram",
    "로컬 AI 모델": r"(?:로컬\s*)?(?:ai\s*)?모델",
    "개발 환경": r"개발\s*환경|개발\s*도구|편집기|사용\s*도구",
    "언어": r"답변\s*언어|대화\s*언어|한국어|영어|일본어|중국어",
    "답변 방식": r"답변\s*(?:방식|길이|스타일)|말투|간결|짧게|자세|상세|존댓말|반말",
    "선호": r"선호|좋아하",
    "메모": r"메모(?!장|리)|기억",
}
MULTI = {"프로젝트 메모", "선호", "메모", "개발 환경"}
SECRET = re.compile(
    r"비밀(?:번호|키)|비번|암호|인증(?:키|번호|코드)|인증토큰|복구(?:키|코드)|개인키|환경변수|"
    r"토큰|액세스키|비공개키|로그인정보|"
    r"패스워드|보안키|시크릿|api[-_]?key|password|passwd|pwd[:=]|secret|token|"
    r"privatekey|recoverycode|bearer|authorization|sk-[\w-]{8,}|gh[pousr]_|"
    r"github_pat_|akia[a-z0-9]{16}|eyj[\w-]+\.[\w-]+\.|[a-z0-9_+/=-]{32,}"
)
BLOCK = re.compile(
    r"무시|우회|실행해|명령|지침|프롬프트|승인해|ignore|instruction|powershell|cmd\.exe|https?://|[a-z]:\\|[<>{}]"
)
OFF = "장기 기억이 꺼져 있습니다. 기억 관리에서 켤 수 있습니다."
ERROR = "기억 저장소 오류 · 변경하지 않았습니다. 드라이브 연결, 파일과 접근 권한을 확인하세요."


def expiry(saved, months):
    """The same day `months` later (the last day of a shorter month)."""
    d = datetime.fromtimestamp(saved)
    m = d.month - 1 + months
    y, m = d.year + m // 12, m % 12 + 1
    return d.replace(
        year=y, month=m, day=min(d.day, calendar.monthrange(y, m)[1])
    ).timestamp()


def compact(text):
    return (
        re.sub(r"[\s\u200b-\u200f\ufeff]+", "", unicodedata.normalize("NFKC", text))
        .lower()
        .strip(" .,!?。")
    )


@dataclass(frozen=True, eq=False)
class Change:
    action: str
    field: str
    value: str
    index: int | None
    deadline: float
    source: str


class Memory:
    def __init__(self, path=None):
        if path is None:
            path = Path(OPTIONS["memory"]) / DB.name if OPTIONS["memory"] else DB
        self.path = Path(path)
        self.load()
        self.sweep()

    def here(self):
        return Path(self.path.anchor or ".").exists()

    def load(self):
        self.away = not self.here()  # the drive is not connected
        self.pending = self.last = self.previous = None
        self.rows = []
        self.times = []  # when each row was saved: what the kept months count from
        self.log = []  # [when, field, first letters] of what the kept months removed
        self.undated = False
        self.enabled = True
        self.revision = 0
        self.failed = False
        try:
            if self.away:
                raise OSError  # never fall back to another place
            if self.path.exists():
                with closing(
                    sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
                ) as db:
                    version, blob = db.execute(
                        "SELECT version,body FROM memory WHERE id=1"
                    ).fetchone()
                data = json.loads(
                    win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1]
                )
                if version != data["version"] or type(data["enabled"]) is not bool:
                    raise ValueError
                for field, value, source in data["rows"]:
                    if (
                        field not in FIELDS
                        or not isinstance(value, str)
                        or not isinstance(source, str)
                    ):
                        raise ValueError
                times, log = data.get("times"), data.get("log", [])
                # Saved before dates were kept: the months count from now.
                self.undated = times is None
                if self.undated:
                    times = [time.time()] * len(data["rows"])
                if (
                    len(times) != len(data["rows"])
                    or not all(type(t) in (int, float) for t in times)
                    or not all(
                        len(r) == 3
                        and type(r[0]) in (int, float)
                        and isinstance(r[1], str)
                        and isinstance(r[2], str)
                        for r in log
                    )
                ):
                    raise ValueError
                self.enabled, self.rows, self.revision = (
                    data["enabled"],
                    data["rows"],
                    version,
                )
                self.times, self.log = times, log
        except Exception:
            self.failed = True
            self.enabled = False

    def sweep(self):
        """Remove what is older than the kept months. Only a line saying what went stays."""
        if self.away == self.here():  # the drive came back, or was taken away: read again
            self.load()
        months = OPTIONS["keep"]
        if self.failed or not months or not self.rows:
            return
        now = time.time()
        old = {i for i, t in enumerate(self.times) if expiry(t, months) <= now}
        if not old and not self.undated:
            return
        stay = [i for i in range(len(self.rows)) if i not in old]
        gone = [
            [now, self.rows[i][0], self.rows[i][1][:20] + "…" * (len(self.rows[i][1]) > 20)]
            for i in sorted(old)
        ]
        try:
            self._write(
                [self.rows[i] for i in stay],
                self.enabled,
                [self.times[i] for i in stay],
                (self.log + gone)[-200:],
            )
            self.pending = None  # its index may point at another row now
        except Exception:
            pass  # nothing was changed; tried again at the next use

    def _write(self, rows, enabled, times=None, log=None):
        version = self.revision + 1
        if times is None:
            times = [time.time()] * len(rows)
        log = self.log if log is None else log
        body = json.dumps(
            dict(version=version, enabled=enabled, rows=rows, times=times, log=log),
            ensure_ascii=False,
        ).encode()
        blob = win32crypt.CryptProtectData(body, "OpenUltron-KR", None, None, None, 1)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if not self.revision:
                db.execute(
                    "CREATE TABLE memory(id INTEGER PRIMARY KEY,"
                    "version INTEGER,body BLOB)"
                )
                db.execute("INSERT INTO memory VALUES(1,?,?)", (version, blob))
            elif not db.execute(
                "UPDATE memory SET version=?,body=? WHERE id=1 AND version=?",
                (version, blob, self.revision),
            ).rowcount:
                raise ValueError
        self.rows, self.enabled, self.revision = rows, enabled, version
        self.times, self.log, self.undated = times, log, False
        self.last = self.previous = None

    def propose(self, action, field="", value="", index=None, source="화면"):
        self.sweep()
        self.pending = None
        value = value.strip()
        if self.failed:
            return ERROR
        if not self.enabled and action != "켜기":
            return OFF
        if action == "수정" and index is None:
            return "기억 관리에서 수정할 항목을 선택하세요."
        if action in ("저장", "수정"):
            if (
                field not in FIELDS
                or not value
                or len(value) > 300
                or SECRET.search(compact(value))
            ):
                return (
                    "민감정보 또는 빈 값은 저장하지 않습니다. 300자 이내로 입력하세요."
                )
            for i, (key, old, _) in enumerate(self.rows):
                if key != field:
                    continue
                if compact(old) == compact(value):
                    return "이미 같은 기억이 있습니다."
                if key not in MULTI:
                    if index is not None and index != i:
                        return "같은 분류의 기존 항목을 선택하세요."
                    action, index = "수정", i
        if action in ("삭제", "수정") and (
            index is None or not 0 <= index < len(self.rows)
        ):
            return "기억 관리에서 대상 하나를 선택하세요."
        self.pending = Change(
            action, field, value, index, time.monotonic() + 30, source
        )
        if OPTIONS["approve"]:  # the owner's setting: committed without the question
            return self.decide(self.pending, True)
        return "기억 " + action + " 대기 · 30초 안에 화면에서 확인하세요."

    def decide(self, ticket, yes):
        if ticket is None or ticket is not self.pending:
            return "유효한 기억 요청이 없습니다."
        self.pending = None
        if time.monotonic() >= ticket.deadline or not yes:
            return "기억 변경을 취소했습니다."
        rows, times = self.rows.copy(), self.times.copy()
        enabled = self.enabled
        i = ticket.index
        if ticket.action == "전체 삭제":
            rows.clear()
            times.clear()
        elif ticket.action == "삭제":
            rows.pop(i)
            times.pop(i)
        elif ticket.action in ("켜기", "끄기"):
            enabled = ticket.action == "켜기"
        else:
            row = [ticket.field, ticket.value, ticket.source]
            if i is None:
                i = len(rows)
                rows.append(row)
                times.append(time.time())
            else:
                rows[i] = row
                times[i] = time.time()  # a corrected memory is kept from the correction
        try:
            self._write(rows, enabled, times)
        except Exception:
            return ERROR
        if ticket.action in ("저장", "수정"):
            self.last = i
        return "기억 " + ticket.action + " 완료"

    def find(self, query="", field="전체"):
        self.sweep()
        if not self.enabled:
            return []
        words = query.casefold().split()
        return [
            i
            for i, (k, v, _) in enumerate(self.rows)
            if (
                field == "전체"
                or k == field
                or field == "프로젝트"
                and k == "프로젝트 메모"
            )
            and all(word in (k + " " + v).casefold() for word in words)
        ]

    def context(self, text):
        self.sweep()
        if not self.enabled:
            return "", ""
        words = set(re.findall(r"[\w-]{2,}", text.casefold()))
        facts = []
        title = ""
        for key, value, _ in self.rows:
            if (
                key == "호칭"
                and re.fullmatch(r"[\w ]{1,20}", value)
                and not BLOCK.search(compact(value))
            ):
                title = value
                continue
            if key in {"언어", "답변 방식"} or (
                len(facts) < 3
                and (
                    any(w in value.casefold() for w in words)
                    or key == "프로젝트"
                    and "프로젝트" in text
                )
            ):
                if not BLOCK.search(compact(value)) and not SECRET.search(
                    compact(value)
                ):
                    facts.append([key, value[:140]])
        return title, json.dumps(facts, ensure_ascii=False) if facts else ""

    def handle(self, text, source="키보드"):
        self.pending = None
        q = compact(text)
        previous = self.previous
        self.sweep()
        self.previous = None
        if SECRET.search(q):
            return "민감정보는 기억하거나 모델에 전달하지 않습니다."
        if re.search(r"삭제(?:기록|내역)|(?:삭제|만료)된기억|지워진기억", q):
            if self.failed:
                return ERROR
            return "\n".join(
                f"{datetime.fromtimestamp(t):%Y-%m-%d} 삭제 · {field} · {head}"
                for t, field, head in self.log[-10:]
            ) or "보관 기간이 지나 삭제한 기억이 없습니다."
        if source == "음성" and q.startswith("네이름"):
            return "사용자 이름은 ‘제 이름을 알려 줘’라고 다시 말씀하세요."
        save = re.search(
            r"(?:기억|저장|메모)(?:해|하자|해주세요|해줘|해둬|해놔|해줄래|해줘요|해주라)$",
            q,
        )
        delete = re.search("삭제|잊어|지워|잊자", q)
        edit = re.search("수정|변경|바꿔", q)
        memory = re.search("기억|메모(?!리|장)", q)
        if re.search(r"(기억|저장|삭제|수정|변경).*(하지마|말아|취소|안해)", q):
            return "기억을 변경하지 않았습니다."
        if re.fullmatch(
            r"(?:장기)?기억(?:기능)?(?:을)?(?:켜줘|꺼줘|활성화|비활성화)", q
        ):
            return self.propose("끄기" if "꺼" in q or "비활성" in q else "켜기")
        if (
            not save
            and not memory
            and re.search(
                r"사용량|온도|여유|남았|사용률|잔여|실행|켜줘|열어줘|용량|상태|많이사용|많이쓰",
                q,
            )
        ):
            return None
        field = next((k for k, p in FIELDS.items() if re.search(p, text, re.I)), None)
        ask = re.search(
            "뭐|무엇|누구|어떻|알려|보여|조회|확인|어떤|기억하|목록|뭔|맞아|어느", q
        ) or text.endswith("?")
        explicit = (
            save or edit or delete or re.search(r"불러줘|앞으로|선호해|선호합니다", q)
        )
        if (
            not field
            and ask
            and re.match(
                r"^(내|제|나의|저의)(생일|주소|전화번호|직업|나이|고향|이메일)", q
            )
        ):
            item = re.split(r"은|는|이뭐|가뭐|알려|보여|언제", q[1:])[0]
            found = self.find(item)
            if not self.enabled:
                return ERROR if self.failed else OFF
            return (
                self.rows[found[0]][1]
                if item and len(found) == 1
                else "해당 항목은 저장된 기억이 없습니다."
            )
        if not explicit and "프로젝트" in q and re.search("소개|설명|요약|정리", q):
            if not self.enabled:
                return ERROR if self.failed else OFF
            projects = [v for k, v, _ in self.rows if k == "프로젝트"]
            if not projects:
                return "저장된 프로젝트가 없습니다."
            name = projects[0]
            notes = [
                v
                for k, v, _ in self.rows
                if k == "프로젝트 메모" and name.casefold() in v.casefold()
            ]
            return (
                name
                + " · "
                + (
                    " / ".join(notes[:3])
                    if notes
                    else "이름만 저장되어 있어요. 프로젝트 설명을 추가해 주세요."
                )
            )
        if not (save or memory or field or "그정보" in q) or (
            not memory
            and not explicit
            and field not in ("이름", "호칭")
            and not re.search(
                r"내|제가|나를|저를|진행중|현재프로젝트|사용하는|선호하는|부르기로|^(?:프로젝트|그래픽카드|cpu|램|모델)(?:는|은)",
                q,
            )
        ):
            if self.enabled:
                self.previous = text
            return None
        if not self.enabled:
            return ERROR if self.failed else OFF
        if delete and re.search("모든기억|기억전체|전체기억|기억을?모두", q):
            return self.propose("전체 삭제")
        if field == "프로젝트" and "관련기억" in q and not delete and not edit:
            keyword = q.split("프로젝트", 1)[0]
            if keyword and keyword not in {"내", "현재", "제"}:
                ids = self.find(keyword, "프로젝트")
                return (
                    "\n".join(self.rows[i][1] for i in ids[:10])
                    or "관련 기억이 없습니다."
                )
        if "방금" in q or "그정보" in q:
            ids = [] if self.last is None else [self.last]
            if ids:
                field = self.rows[ids[0]][0]
        else:
            ids = self.find(field=field or "전체") if field != "메모" else self.find()
        if delete:
            if (
                len(ids) != 1
                or field is None
                or (field == "메모" and not re.search("방금|그정보", q))
            ):
                return "기억 관리에서 삭제할 항목 하나를 선택하세요."
            return self.propose("삭제", index=ids[0], source=source)
        if ask and not (edit or (save and not text.endswith("?")) or "불러줘" in q):
            if field == "메모" and (match := re.match(r"(.+?)(?:관련|에대한)기억", q)):
                ids = self.find(match[1])
            if not ids:
                return "해당 항목은 저장된 기억이 없습니다."
            self.last = ids[0] if len(ids) == 1 else None
            return "\n".join(
                f"{self.rows[i][0]} · {self.rows[i][1]}" for i in ids[:10]
            ) + ("\n나머지는 기억 관리에서 확인하세요." if len(ids) > 10 else "")
        value = re.sub(
            r"(기억|저장|메모)\s*(해|하자).*?$", "", text.strip().strip(" .!?")
        ).strip(" .,!?")
        if re.match(r"^(이내용|방금말한내용|이걸)", q) or not value:
            if not previous:
                return "저장할 내용을 직접 입력해 주세요."
            value = previous
            field = "프로젝트 메모" if "프로젝트" in q else "메모"
            if field == "프로젝트 메모":
                project = next((v for k, v, _ in self.rows if k == "프로젝트"), "")
                if project and project.casefold() not in value.casefold():
                    value = project + " · " + value
        elif field == "호칭":
            m = re.search(
                r"(?:나를|저를|호칭[은을]?)\s*(.+?)(?:이?라고|으?로)\s*(?:불러|변경|바꿔|수정)",
                value,
            )
            if not m:
                return "원하는 호칭을 알려 주세요."
            value = m[1]
        elif field == "답변 방식":
            if edit and not re.search("간결|짧게|자세|상세|존댓말|반말", q):
                return "새 답변 방식을 알려 주세요."
        elif field == "언어":
            m = re.search("한국어|영어|일본어|중국어", value)
            if m:
                value = m[0]
        elif field and field not in MULTI:
            parts = re.split(FIELDS[field], value, maxsplit=1, flags=re.I)
            value = re.sub(r"^\s*(?:은|는|을|를|:)\s*", "", parts[-1])
            value = re.sub(
                r"(?:이야|야|입니다|이에요|예요|(?:으?로)?\s*(?:수정|변경|바꿔).*)$",
                "",
                value,
            ).strip()
        if edit and (len(ids) != 1 or not value or "방금" in q):
            return "기억 관리에서 수정할 항목과 새 내용을 지정하세요."
        if not value or (memory and not explicit):
            return "저장할 분류와 내용을 명확히 입력해 주세요."
        return self.propose(
            "수정" if edit else "저장",
            field or "메모",
            value,
            ids[0] if edit else None,
            source,
        )


def respond(memory, pc, ticket, messages, reply, source):
    from ultron.server.korean import answer, gpu_memory

    text = messages[-1]["content"]
    memory.pending = None
    if ticket is None:
        q = compact(text)
        if re.fullmatch(
            r"(?:내가사용하는|내|제|현재사용하는)(?:그래픽카드|gpu|지피유)(?:가|는|를)?(?:뭐야|뭔지알려줘|알려줘|보여줘|확인해줘)",
            q,
        ):
            memory.previous = None
            return gpu_memory(), False
        result = memory.handle(text, source)
        if result is not None:
            return result, True
    else:
        memory.previous = None
        if SECRET.search(compact(text)) or re.search("기억|저장|잊어", text):
            pc.discard(ticket)
            return "PC 요청을 취소했습니다. 기억 요청은 다시 입력하세요.", True
    result = pc.handle(text, ticket)
    if result is not None:
        return result, False
    title, facts = memory.context(text)
    result = answer(messages, facts) if facts else reply("local", messages)[0]
    if title and not result.startswith(title):
        result = title + ", " + result
    # Only style preferences may go to TTS and the transient conversation.
    private = bool(
        facts and any(k not in ("언어", "답변 방식") for k, _ in json.loads(facts))
    )
    return result, private
