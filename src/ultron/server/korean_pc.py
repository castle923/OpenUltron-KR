"""Local tool selection for the Korean Windows assistant."""

import re
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx
import psutil
import win32api
import win32con
import win32gui
import win32process

from ultron.server.korean import MODEL
from ultron.server.korean_config import OPTIONS

URL = "http://127.0.0.1:11434/api/chat"
APPS = {
    "notepad": "메모장",
    "calculator": "계산기",
    "explorer": "파일 탐색기",
    "chrome": "Chrome",
    "edge": "Microsoft Edge",
    "taskmgr": "작업 관리자",
    "settings": "Windows 설정",
}
METRICS = [
    "time",
    "date",
    "cpu",
    "ram",
    "gpu",
    "temperature",
    "vram",
    "disk",
    "drives",
    "programs",
    "top_memory",
]
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "pc_status",
            "description": "실제 PC 정보 조회. 필요한 항목을 모두 "
            "metrics 배열에 넣는다.",
            "parameters": {
                "type": "object",
                "properties": {
                    "metrics": {
                        "type": "array",
                        "items": {"type": "string", "enum": METRICS},
                    }
                },
                "required": ["metrics"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "허용 프로그램 하나의 실행 승인 요청",
            "parameters": {
                "type": "object",
                "properties": {"name": {"type": "string", "enum": list(APPS)}},  # the fixed seven
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel",
            "description": "이전 작업의 취소 또는 하지 말라는 요청",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]
INSTRUCTIONS = """한국어 Windows 명령을 도구 호출 한 개로 변환한다. 설명은 쓰지 않는다.
pc_status의 metrics 규칙:
현재 시각=time, 오늘 날짜=date, CPU 사용률/상태=cpu, 시스템 메모리/램=ram,
그래픽카드 사용률/부하/상태=gpu, 그래픽카드 온도=temperature,
GPU 메모리/비디오램=vram, C 드라이브 공간=disk, 연결된 드라이브 목록=drives,
실행 중인 프로그램 목록=programs, 메모리 사용 상위 프로그램=top_memory.
온도나 몇 도인지 묻지 않으면 temperature를 추가하지 않는다.
GPU 온도만 물으면 temperature만, GPU 메모리만 물으면 vram만.
CPU와 GPU 상태는 ["cpu","gpu"].
open_app의 name: 메모장=notepad, 계산기=calculator, 파일 탐색기=explorer,
크롬=chrome, 엣지=edge, 작업 관리자=taskmgr, 윈도우 설정=settings.
취소나 하지 마는 cancel. 지원하지 않는 작업은 도구 호출 없이 거절한다."""


def select_tool(text):
    response = httpx.post(
        URL,
        json={
            "model": MODEL,
            "think": False,
            "stream": False,
            "tools": TOOLS,
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": text},
            ],
            "options": {"num_ctx": 4096, "temperature": 0, "num_predict": 128},
        },
        timeout=90,
        trust_env=False,
    )
    response.raise_for_status()
    data = response.json()
    calls = data["message"].get("tool_calls") or []
    if (
        not isinstance(calls, list)
        or len(calls) != 1
        or data.get("done_reason") != "stop"
    ):
        return None
    fn = calls[0]["function"]
    args = fn["arguments"]
    if not isinstance(args, dict):
        return None
    if (
        fn["name"] == "open_app"
        and set(args) == {"name"}
        and isinstance(args["name"], str)
        and args["name"] in APPS
    ):
        return ("open_app", args["name"])
    if fn["name"] == "cancel" and not args:
        return ("cancel",)
    if fn["name"] == "pc_status" and set(args) == {"metrics"}:
        metrics = args["metrics"]
        if isinstance(metrics, list) and metrics and all(x in METRICS for x in metrics):
            return ("pc_status", *sorted(set(metrics)))
    return None


WINDOWS = Path(win32api.GetWindowsDirectory())
SYSTEM = Path(win32api.GetSystemDirectory())
PATHS = {
    "notepad": SYSTEM / "notepad.exe",
    "calculator": SYSTEM / "calc.exe",
    "explorer": WINDOWS / "explorer.exe",
    "taskmgr": SYSTEM / "Taskmgr.exe",
    "settings": WINDOWS / "ImmersiveControlPanel/SystemSettings.exe",
    "chrome": Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    "edge": Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
}
ALIASES = {
    "notepad": r"메모장|노트패드|notepad",
    "calculator": r"계산기|calculator",
    "explorer": r"(?:파일|윈도우)?탐색기|explorer",
    "chrome": r"(?:구글)?크롬|chrome",
    "edge": r"(?:마이크로소프트)?(?:에지|엣지)|edge",
    "taskmgr": r"작업관리자|taskmanager",
    "settings": r"(?:윈도우|윈도|windows)?설정|settings",
}
APP_WORDS = re.compile("|".join(ALIASES.values()))
CORE = tuple(APPS)  # the model's tool knows only these; installed programs are matched by name alone
# Never offered, even with approval: they run commands or change the system.
BLOCKED = re.compile(
    r"cmd|powershell|pwsh|bash|git|wsl|python|terminal|regedit|msiexec|uninst|unins|제거|"
    r"setup|install|설치|update|업데이트|repair|복구"
)
NICKNAMES = {
    "word": "워드",
    "excel": "엑셀",
    "powerpoint": "파워포인트|피피티|ppt",
    "outlook": "아웃룩",
    "onenote": "원노트",
    "한글2022": "한글|한컴오피스",
    "acrobatreader": "아크로뱃(?:리더)?",
    "카카오톡": "카톡|kakaotalk",
    "discord": "디스코드",
    "visualstudiocode": "vscode|브이에스코드|비주얼스튜디오코드",
    "brave": "브레이브",
    "opera브라우저": "오페라|opera",
    "vlcmediaplayer": "vlc|브이엘씨",
    "팟플레이어": "potplayer",
    "epicgameslauncher": "에픽게임즈|에픽",
    "라이엇클라이언트": "라이엇|riotclient|riot",
    "stove": "스토브",
    "bandizip": "반디집",
}


def installed():
    """Programs in the Start Menu, as {key: (label, exe)}. Shells, installers and Windows tools are left out."""
    import os

    try:
        import pythoncom
        import win32timezone  # noqa: F401  GetPath returns file times; a frozen build misses it otherwise
        from win32com.shell import shell

        pythoncom.CoInitialize()
        link = pythoncom.CoCreateInstance(
            shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IShellLink
        )
        file = link.QueryInterface(pythoncom.IID_IPersistFile)
    except Exception:  # no COM here: nothing beyond the fixed list
        return {}
    found = {}
    for root in ("ProgramData", "APPDATA"):
        menu = Path(os.environ.get(root, "")) / "Microsoft/Windows/Start Menu/Programs"
        for shortcut in sorted(menu.rglob("*.lnk"), key=lambda p: len(p.stem)):
            try:
                file.Load(str(shortcut))
                exe = Path(link.GetPath(shell.SLGP_RAWPATH)[0])
            except Exception:
                continue
            key = compact(shortcut.stem)
            if (
                key
                and exe.suffix.lower() == ".exe"
                and exe.is_file()
                and WINDOWS not in exe.parents
                and not BLOCKED.search(key)
                and not BLOCKED.search(exe.name.lower())
                and exe not in PATHS.values()
                and exe not in (path for _, path in found.values())  # shortest name wins
            ):
                found.setdefault(key, (shortcut.stem, exe))
    return found
LAUNCH = (
    r"(?:을|를)?(?:좀)?(?:실행|시작|열어|켜|띄워|오픈)"
    r"(?:시켜|해)?(?:줘|주세요|줄래|줄수있어|봐|줘요|라|요)?"
)
YES = {
    "승인",
    "승인해",
    "실행해",
    "진행해",
    "승인합니다",
    "이번실행을승인합니다",
    "실행해주세요",
    "진행해주세요",
}
NO = re.compile(r"취소|하지마|하지말|그만|안돼|아니|말아줘|중지")
PC = re.compile(
    r"무슨요일|오늘요일|몇시|시각|몇월|며칠|날짜|오늘몇|현재시간|지금시간|cpu|씨피유|시피유|프로세서|메모리|램|ram|그래픽|gpu|지피유|드라이브|디스크|실행중|프로세스|프로그램|앱목록|저장공간|온도"
)
UNSUPPORTED = re.compile(
    r"삭제|지워|옮겨|이동해|덮어|종료|꺼줘|재부팅|강제|파워셸|powershell|cmd|명령프롬프트|시작프로그램|포맷|설치해|제거해|전송해"
)


def compact(text):
    return re.sub(r"\s+", "", text.lower()).strip(" .!?。")


for _key, (_label, _exe) in installed().items():
    if _key not in APPS:
        APPS[_key], PATHS[_key] = _label, _exe
        ALIASES[_key] = "|".join(filter(None, (re.escape(_key), NICKNAMES.get(_key))))


def explicit_app(q):
    for key, alias in ALIASES.items():
        if re.fullmatch(r"(?:울트론[,，]?)?(?:지금)?(?:" + alias + r")" + LAUNCH, q):
            return key
    return None


def windows_for(key):
    """Find visible application windows, including Windows 11 packaged apps."""
    names = {
        "calculator": {"calculatorapp.exe", "calculator.exe", "calc.exe"},
        "settings": {"systemsettings.exe"},
    }.get(key, {PATHS[key].name.lower()})
    result = []

    def process_name(hwnd):
        try:
            return (
                psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1])
                .name()
                .lower()
            )
        except (psutil.Error, win32gui.error):
            return ""

    def inspect(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowTextLength(hwnd):
            return
        if key == "explorer":
            if win32gui.GetClassName(hwnd) == "CabinetWClass":
                result.append(hwnd)
            return
        name = process_name(hwnd)
        if name in names:
            result.append(hwnd)
        elif name == "applicationframehost.exe" and key in ("calculator", "settings"):
            children = []
            win32gui.EnumChildWindows(
                hwnd, lambda child, _: children.append(process_name(child)), None
            )
            if names.intersection(children):
                result.append(hwnd)

    win32gui.EnumWindows(inspect, None)
    return result


def launch(key):
    path = PATHS[key]
    label = APPS[key]
    if not path.is_file():
        return f"{label} 실행 파일을 찾지 못했습니다."
    try:
        existing = windows_for(key)
        if existing:
            hwnd = existing[0]
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            try:
                win32gui.SetForegroundWindow(hwnd)
            except win32gui.error:
                pass
            return f"{label} 창이 이미 열려 있어 새로 실행하지 않았습니다."
        if key in ("settings", "taskmgr"):
            import os

            os.startfile("ms-settings:" if key == "settings" else str(path))
        else:
            subprocess.Popen([str(path)], cwd=path.parent)
        for _ in range(50):
            time.sleep(0.16)
            if windows_for(key):
                return f"{label} 창이 열린 것을 확인했습니다."
    except (OSError, win32gui.error, psutil.Error):
        return f"{label} 실행 또는 창 확인에 실패했습니다."
    return f"{label} 실행을 요청했으나 창을 확인하지 못했습니다."


def memory_ranking():
    # Same per-executable working-set aggregation as pc_control.system_status.
    totals = {}
    for proc in psutil.process_iter(["name", "memory_info"]):
        name, mem = proc.info["name"], proc.info["memory_info"]
        if mem and name and proc.pid:
            totals[name] = totals.get(name, 0) + mem.rss
    if not totals:
        raise OSError
    return sorted(totals.items(), key=lambda pair: -pair[1])


def status(items):
    from ultron.server.korean import gpu_memory

    now = datetime.now()
    results = []
    for metric in items:
        try:
            if metric == "time":
                line = now.strftime("현재 %H시 %M분 %S초입니다.")
            elif metric == "date":
                line = now.strftime("오늘은 %Y년 %m월 %d일입니다.")
            elif metric == "cpu":
                line = f"CPU 사용률 {psutil.cpu_percent(0.3):.1f}%"
            elif metric == "ram":
                mem = psutil.virtual_memory()
                line = (
                    f"RAM 전체 {mem.total / 2**30:.2f} GiB, "
                    f"사용 {(mem.total - mem.available) / 2**30:.2f} GiB, "
                    f"사용 가능 {mem.available / 2**30:.2f} GiB"
                )
            elif metric == "disk":
                disk = shutil.disk_usage("C:/")
                line = (
                    f"C 드라이브 전체 {disk.total / 2**30:.2f} GiB, "
                    f"여유 {disk.free / 2**30:.2f} GiB"
                )
            elif metric == "drives":
                drives = win32api.GetLogicalDriveStrings().strip("\0").split("\0")
                if not drives[0]:
                    raise OSError
                line = "연결된 드라이브 " + ", ".join(drives)
            elif metric == "vram":
                line = gpu_memory()
            elif metric in ("gpu", "temperature"):
                field, label, unit = (
                    ("utilization.gpu", "GPU 사용률", "%")
                    if metric == "gpu"
                    else ("temperature.gpu", "GPU 온도", "°C")
                )
                output = subprocess.check_output(
                    [
                        str(SYSTEM / "nvidia-smi.exe"),
                        "--query-gpu=" + field,
                        "--format=csv,noheader,nounits",
                    ],
                    text=True,
                    timeout=5,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                line = (
                    label
                    + " "
                    + ", ".join(f"{int(x)}{unit}" for x in output.strip().split("\n"))
                )
            elif metric == "programs":
                line = "실행 중인 프로세스 이름 목록\n" + ", ".join(
                    name for name, _ in memory_ranking()
                )
            elif metric == "top_memory":
                line = (
                    "메모리 사용 상위 프로그램 (프로세스별 작업 집합 합계)\n"
                    + ", ".join(
                        f"{n} {b / 2**20:.0f} MiB" for n, b in memory_ranking()[:6]
                    )
                )
            else:
                raise ValueError
        except (
            OSError,
            ValueError,
            psutil.Error,
            subprocess.SubprocessError,
            win32gui.error,
        ):
            line = f"{metric} 정보를 조회하지 못했습니다."
        results.append(line)
    return "\n".join(results)


@dataclass(frozen=True, eq=False)
class Request:
    key: str
    deadline: float


class Session:
    """Owned by one interactive client. HTTP requests cannot approve desktop actions."""

    def __init__(self):
        self.request = None
        self.lock = threading.Lock()
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            self.request = None

    def discard(self, ticket):
        with self.lock:
            if ticket is self.request:
                self.request = None

    def expire(self):
        with self.lock:
            if self.request and time.monotonic() >= self.request.deadline:
                self.request = None
                return True
        return False

    def handle(self, text, ticket=None):
        q = compact(text)
        with self.lock:
            if self.closed:
                return "세션이 종료되었습니다."
            pending = self.request
            if ticket is not pending:
                return "승인 대상이 바뀌었거나 만료되었습니다."
            self.request = None
        if NO.search(q):
            return "취소했습니다. 실행하지 않았습니다."
        if q in YES and "?" not in text and "？" not in text:
            if not pending or time.monotonic() >= pending.deadline:
                return "유효한 승인 요청이 없습니다. 실행하지 않았습니다."
            return launch(pending.key)
        if UNSUPPORTED.search(q):
            return "지원하지 않는 작업입니다. 시스템을 변경하지 않았습니다."
        app = explicit_app(q)
        if pending:
            return "이전 요청을 취소했습니다. 새 요청은 다시 말씀해 주세요."
        if not app and (
            APP_WORDS.search(q) or re.search(r"실행해|열어|켜줘|띄워|시작해", q)
        ):
            return "허용된 앱 하나의 이름과 실행할 동작을 명확하게 말씀해 주세요."
        if re.fullmatch(r"오늘(?:은|이)?(?:무슨)?요일(?:이야|인가요|알려줘)?", q):
            return (
                "오늘은 " + "월화수목금토일"[datetime.now().weekday()] + "요일입니다."
            )
        if not app and not PC.search(q):
            return None
        if (
            not app
            and re.search(
                r"vram|브이램|(?:gpu|지피유|그래픽카드|비디오)(?:의)?(?:메모리|램)", q
            )
            and not re.search(r"cpu|온도|사용률|상태|드라이브|프로그램", q)
        ):
            return status(["vram"])
        if app and app not in CORE:
            # An installed program: its full name plus a launch word is the whole match.
            call = ("open_app", app)
        else:
            try:
                call = select_tool(text)
            except (
                httpx.HTTPError,
                ValueError,
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
            ):
                return "로컬 도구 선택에 실패했습니다. Ollama 연결과 모델을 확인해 주세요."
        if app:
            if call != ("open_app", app):
                return "요청과 모델의 앱 선택이 일치하지 않아 실행하지 않았습니다."
            if not PATHS[app].is_file():
                return f"{APPS[app]} 실행 파일을 찾지 못했습니다."
            with self.lock:
                if self.closed:
                    return "세션이 종료되었습니다."
                if not OPTIONS["approve"]:
                    self.request = Request(app, time.monotonic() + 30)
            if OPTIONS["approve"]:  # the owner's setting: no question, same allow list
                return launch(app)
            return (
                f"{APPS[app]} 창을 열까요? 기존 창이 있으면 그 창을 사용합니다. "
                "30초 안에 선택해 주세요."
            )
        if call and call[0] == "pc_status":
            return status(call[1:])
        return "조회할 항목을 확인하지 못했습니다. 실행한 작업은 없습니다."
