"""Read bounded local files without executing document content or following links."""

import csv
import io
import json
import msvcrt
import os
import re
import stat
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import win32file

from ultron.security.file_policy import _is_sensitive_file_py
from ultron.server.korean_memory import SECRET, compact
from ultron.tools.storage.ingest import _should_skip_dir

TYPES = {
    ".txt",
    ".md",
    ".markdown",
    ".pdf",
    ".docx",
    ".csv",
    ".json",
    ".xlsx",
    ".pptx",
    ".hwpx",
}
MAX = 12 * 1024**2
EXCLUDE = {
    "windows",
    "program files",
    "program files (x86)",
    "programdata",
    "system volume information",
    "cache",
    "caches",
    "user data",
    "profiles",
    "mozilla",
    "chrome",
    "edge",
    "firefox",
    "brave-browser",
    "credentials",
    "microsoftedge",
    "inetcache",
    "cacheddata",
    "$recycle.bin",
    "local storage",
    "site-packages",
    "microsoftedgebackups",
    "opera software",
    "tor browser",
    "keychains",
    "vault",
    "dist-packages",
}
DENY = re.compile(
    r"password|credential|private[_ -]?key|secret|token|api[_ -]?key|cookies|"
    r"login data|비밀번호|인증키|개인키|복구코드|환경변수",
    re.I,
)


def check_part(path):
    s = path.lstat()
    if s.st_file_attributes & (
        stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_SYSTEM
    ):
        raise PermissionError("링크 또는 시스템 경로")
    return s


def allowed_root(root):
    if (
        not re.fullmatch("[a-zA-Z]:", root.drive)
        or not root.is_absolute()
        or len(root.parts) < 2
        or root
        in (
            Path.home(),
            Path.home().parent,
            Path(os.environ["LOCALAPPDATA"]),
            Path(os.environ["APPDATA"]),
        )
        or win32file.GetDriveType(root.anchor) != 3
    ):
        raise PermissionError("로컬 문서 하위 폴더를 선택하세요.")
    temp = Path(tempfile.gettempdir())
    if root == temp or (
        root.is_relative_to(Path.home() / "AppData") and not root.is_relative_to(temp)
    ):
        raise PermissionError("앱 데이터 및 공용 임시 경로 제외")
    p = Path(root.anchor)
    for name in root.parts[1:]:
        if (
            _should_skip_dir(name.lower())
            or name.lower() in EXCLUDE
            or ":" in name
            or name.endswith((".", " "))
        ):
            raise PermissionError("제외 경로")
        p /= name
        check_part(p)
    if not root.is_dir() or root.resolve(strict=True) != root:
        raise PermissionError("경로 확인 실패")
    return root


def stamp(root, path):
    if not path.is_relative_to(root) or path.suffix.lower() not in TYPES:
        raise PermissionError
    name = path.name
    if (
        name.startswith((".", "~", "$"))
        or ":" in name
        or DENY.search(name)
        or _is_sensitive_file_py(name)
    ):
        raise PermissionError
    s = check_part(path)
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or s.st_size > MAX:
        raise PermissionError
    return [s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino]


def read(root, path, expected):
    if not path.is_relative_to(root) or ".." in path.parts:
        raise PermissionError
    allowed_root(path.parent)
    if stamp(root, path) != expected:
        raise PermissionError
    with path.open("rb") as f:
        handle = msvcrt.get_osfhandle(f.fileno())
        actual = Path(
            win32file.GetFinalPathNameByHandle(handle, 0).removeprefix("\\\\?\\")
        )
        if actual != path or os.fstat(f.fileno()).st_nlink != 1:
            raise PermissionError
        data = f.read(MAX + 1)
    if len(data) > MAX or stamp(root, path) != expected:
        raise PermissionError
    return data


def decode(data):
    if b"\0" in data:
        raise ValueError("바이너리")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp949")


def office(ext, data):
    if data.startswith(b"\xd0\xcf"):
        raise ValueError("암호화 또는 구형 문서")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        if (
            len(infos) > 1500
            or sum(i.file_size for i in infos) > 32 * 1024**2
            or any(
                i.flag_bits & 1 or i.file_size > max(65536, 150 * i.compress_size)
                for i in infos
            )
        ):
            raise ValueError("압축 제한 또는 암호화")

        def xml(name):
            raw = z.read(name)
            if b"<!DOCTYPE" in raw.replace(b"\0", b"").upper():
                raise ValueError("외부 선언")
            return ET.fromstring(raw)

        def txt(node):
            return "".join(t.text or "" for t in node.iterfind(".//{*}t"))

        names = z.namelist()
        if ext == ".docx":
            body = xml("word/document.xml").find("{*}body")
            for n, node in enumerate(body, 1):
                if node.tag.endswith("}tbl"):
                    for i, row in enumerate(node.findall("{*}tr"), 1):
                        yield (
                            f"표 {n} · {i}행",
                            " | ".join(txt(c) for c in row.findall("{*}tc")),
                        )
                else:
                    yield f"{n}문단", txt(node)
        elif ext == ".xlsx":
            shared = (
                [txt(c) for c in xml("xl/sharedStrings.xml")]
                if "xl/sharedStrings.xml" in names
                else []
            )
            for name in sorted(names):
                if not re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name):
                    continue
                for n, row in enumerate(xml(name).iterfind(".//{*}row"), 1):
                    cells = []
                    for c in row.findall("{*}c"):
                        v = c.findtext("{*}v") or txt(c)
                        if c.get("t") == "s":
                            v = shared[int(v)]
                        cells.append(f"{c.get('r', '')}={v}")
                    yield f"{Path(name).stem} · {row.get('r', n)}행", " | ".join(cells)
        else:
            ppt = ext == ".pptx"
            pattern = (
                r"ppt/slides/slide(\d+)\.xml" if ppt else r"Contents/section(\d+)\.xml"
            )
            for name in sorted(names, key=lambda v: (len(v), v)):
                if m := re.fullmatch(pattern, name):
                    for i, p in enumerate(xml(name).iterfind(".//{*}p"), 1):
                        yield (
                            ("슬라이드 " if ppt else "구역 ") + m[1] + f" · {i}문단",
                            txt(p),
                        )


def units(ext, data):
    if ext == ".pdf":
        import pypdfium2 as pdf

        try:
            doc = pdf.PdfDocument(data)
        except pdf.PdfiumError as e:
            raise ValueError("PDF 암호 또는 손상") from e
        try:
            if len(doc) > 500:
                raise ValueError("PDF 페이지 제한")
            for i in range(len(doc)):
                page = doc[i]
                try:
                    yield f"{i + 1}쪽", page.get_textpage().get_text_bounded()
                finally:
                    page.close()
        finally:
            doc.close()
    elif ext == ".csv":
        rows = csv.reader(io.StringIO(decode(data), newline=""), strict=True)
        headers = next(rows, [])
        yield "1행", " | ".join(headers)
        for i, row in enumerate(rows, 2):
            yield (
                f"{i}행",
                " | ".join(
                    f"{headers[j] if j < len(headers) else j + 1}={v}"
                    for j, v in enumerate(row)
                ),
            )
    elif ext in (".md", ".markdown", ".txt", ".json"):
        text = decode(data)
        if ext == ".json":
            json.loads(text)
        heading = ""
        for n, line in enumerate(text.splitlines(), 1):
            if ext in (".md", ".markdown") and line.startswith("#"):
                heading = line.strip("# ")[:60] + " · "
            yield heading + f"{n}줄", line
    else:
        yield from office(ext, data)


def extract(path, data):
    # Keep page, heading and row boundaries. Group nearby short text lines.
    out = []
    total = 0
    ext = path.suffix.lower()
    for loc, raw in units(ext, data):
        line = " ".join(raw.split())
        if not line:
            continue
        if (
            SECRET.search(line.casefold())
            or DENY.search(line)
            or re.search(r"비밀번호|인증토큰|api키|복구코드|privatekey", compact(line))
        ):
            raise ValueError("민감정보 제외")
        total += len(line)
        if total > 500000 or len(out) >= 2000:
            raise ValueError("문서 분량 제한")
        if (
            ext in (".txt", ".md", ".markdown", ".json")
            and out
            and len(out[-1][1]) + len(line) < 460
            and not line.startswith("#")
        ):
            start = out[-1][0].split("~")[0]
            out[-1] = [start + "~" + loc.split(" · ")[-1], out[-1][1] + "\n" + line]
        else:
            for i in range(0, len(line), 520):
                out.append([loc, line[i : i + 600]])
                if i + 600 >= len(line):
                    break
    if not out:
        raise ValueError("텍스트 없음 · PDF는 OCR 필요 가능")
    return out
