"""Non-sensitive desktop options. No credentials or conversation data."""

import json
import os
import re
import tempfile
import time
from pathlib import Path

FILE = Path(os.environ["LOCALAPPDATA"]) / "OpenUltron-KR" / "settings.json"
DEFAULTS = dict(
    font=11,
    theme="남색",
    motion=True,
    size=104,
    top=True,
    hide=False,
    read=True,
    visible=True,
    mic=-1,
    rate=0,
    volume=100,
    tokens=384,
    timeout=120,
    lead=0,
    snooze=5,
    follow=0,
    logging=False,
    window="660x590",
    approve=False,  # True: run what would wait for approval at once, deletions included
    memory="",  # folder for long-term memory; "" is the app's own data folder
    keep=0,  # months a memory is kept; 0 keeps it until it is deleted by hand
    orb="",
)
OPTIONS = DEFAULTS.copy()
LIMITS = {
    "font": (9, 20),
    "size": (72, 128),
    "mic": (-1, 4096),
    "rate": (-10, 10),
    "volume": (0, 100),
    "tokens": (64, 2048),
    "timeout": (5, 300),
    "lead": (0, 1440),
    "snooze": (1, 120),
    "follow": (0, 30),
    "keep": (0, 120),
}


def validate(raw):
    if not isinstance(raw, dict) or raw.keys() - DEFAULTS.keys():
        raise ValueError
    for key, v in raw.items():
        if type(v) is not type(DEFAULTS[key]):
            raise ValueError
        if key in LIMITS and not LIMITS[key][0] <= v <= LIMITS[key][1]:
            raise ValueError
    values = {**DEFAULTS, **raw}
    if (
        values["theme"] not in ("남색", "고대비")
        or not re.fullmatch(
            r"\d{3,4}x\d{3,4}(?:[+-]-?\d{1,5}[+-]-?\d{1,5})?", values["window"]
        )
        or not re.fullmatch(r"(?:[+-]-?\d{1,5}[+-]-?\d{1,5})?", values["orb"])
        or not re.fullmatch(r'(?:[A-Za-z]:\\[^<>:"|?*/]{0,200})?', values["memory"])
    ):
        raise ValueError
    return values


def load():
    OPTIONS.update(DEFAULTS)
    try:
        if FILE.exists():
            if FILE.stat().st_size > 32768:
                raise ValueError
            OPTIONS.update(validate(json.loads(FILE.read_text(encoding="utf8"))))
    except (OSError, ValueError, TypeError):
        return "설정 손상 또는 읽기 실패 · 원본을 보존합니다. 권한을 확인하세요."
    return ""


def save(values):
    values = validate(values)
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=FILE.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        temp.write_text(json.dumps(values), encoding="utf8")
        os.replace(temp, FILE)
    finally:
        temp.unlink(missing_ok=True)
    OPTIONS.update(values)


def record(event):
    if not OPTIONS["logging"] or event not in (
        "시작",
        "종료",
        "처리 오류",
        "설정 저장",
        "진단",
    ):
        return
    try:
        path = FILE.with_name("health.log")
        now = int(time.time())
        rows = (
            path.read_text(encoding="utf8").splitlines()
            if path.exists() and path.stat().st_size < 32768
            else []
        )
        rows = [
            r
            for r in rows[-199:]
            if re.fullmatch(r"\d{1,12} (?:시작|종료|처리 오류|설정 저장|진단)", r)
            and int(r.split(" ")[0]) > now - 604800
        ]
        path.write_text("\n".join([*rows, f"{now} {event}"]) + "\n", encoding="utf8")
    except (OSError, ValueError):
        pass
