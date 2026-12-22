"""Run in an isolated build venv with requirements-kr and PyInstaller."""

import hashlib
import importlib.metadata as meta
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]


def build(out):
    os.chdir(root)
    sys.path.insert(0, str(root / "src"))
    from ultron.server import korean_speaker as speaker
    from ultron.server import korean_voice as voice
    from ultron.ultron_desktop import orb_frames

    name = "OpenUltron-KR"
    dest = out / name
    archive = out / f"{name}.zip"
    if dest.exists() or archive.exists():
        raise FileExistsError("Choose an empty output folder")
    speaker.check_model()
    whisper = voice.model_path()
    if not whisper:
        raise FileNotFoundError("Whisper small")
    work = root / ".runtime" / "kr-freeze"
    work.mkdir(parents=True, exist_ok=True)
    icon = work / "kr.ico"
    orb_frames("idle", 128)[0].save(icon)
    args = [
        "--name",
        name,
        "--windowed",
        "--onedir",
        "--noupx",
        "--icon",
        str(icon),
        "--distpath",
        str(out),
        "--workpath",
        str(work),
        "--specpath",
        str(work),
        "--paths",
        str(root / "src"),
        "--add-data",
        str(root / "src/ultron/widget_orb") + ":ultron/widget_orb",
        "--hidden-import",
        "win32timezone",
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "IPython",
        "--exclude-module",
        "torch",
        "--exclude-module",
        "matplotlib",
    ]
    for pkg in ["faster_whisper", "ctranslate2", "av", "pypdfium2_raw", "onnxruntime"]:
        args += ["--collect-all", pkg]
    for pkg in [
        "huggingface_hub",
        "tokenizers",
        "tqdm",
        "filelock",
        "pyyaml",
        "packaging",
        "fsspec",
        "httpx",
        "numpy",
    ]:
        args += ["--copy-metadata", pkg]
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", *args, "scripts/kr_desktop.py"],
        check=True,
    )
    models = dest / "models"
    small = models / "whisper-small"
    small.mkdir(parents=True)
    for f in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
        shutil.copy2(whisper / f, small / f)
    shutil.copy2(speaker.voice_id.MODEL, models / speaker.voice_id.MODEL.name)
    for f in ("LICENSE", "NOTICE"):
        shutil.copy2(root / f, dest / f)
    shutil.copy2(root / "deploy/kr-readme.txt", dest / "사용안내.txt")
    licenses = dest / "licenses"
    licenses.mkdir()
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")
    shutil.copy2(root / "deploy/whisper-license.txt", licenses / "Whisper.txt")
    for dist in meta.distributions():
        for f in dist.files or []:
            if not any(
                f.name.lower().startswith(k) for k in ("license", "notice", "copying")
            ) or f.suffix in (".py", ".pyc"):
                continue
            if ".." in f.parts:
                continue
            target = licenses / dist.name / Path(f)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(f), target)
    manifest = []
    for f in sorted(dest.rglob("*")):
        if not f.is_file():
            continue
        if f == dest / "_internal/certifi/cacert.pem":
            import certifi

            if f.read_bytes() != Path(certifi.where()).read_bytes():
                raise ValueError("CA bundle changed")
        elif f.suffix.lower() in {
            ".db",
            ".dpapi",
            ".sqlite",
            ".sqlite3",
            ".env",
            ".log",
            ".wav",
            ".pem",
            ".key",
            ".npy",
        } or f.name in ("settings.json", "owner.npy"):
            raise ValueError(f.name)
        with f.open("rb") as stream:
            manifest.append(
                hashlib.file_digest(stream, "sha256").hexdigest()
                + "  "
                + f.relative_to(dest).as_posix()
            )
    (dest / "SHA256SUMS.txt").write_text("\n".join(manifest) + "\n", encoding="utf8")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for f in sorted(dest.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(out))
    for target in [dest / f"{name}.exe", archive]:
        with target.open("rb") as stream:
            print(
                target.name,
                target.stat().st_size,
                hashlib.file_digest(stream, "sha256").hexdigest(),
            )


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist").resolve())
