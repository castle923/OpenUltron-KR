"""Windowed entry point. --self-test uses isolated storage and synthetic speech."""

import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["ULTRON_KR_LOCAL"] = "1"


def check(folder, write):
    os.environ["LOCALAPPDATA"] = str(folder)
    import io
    import tkinter as tk
    import zipfile

    import pypdfium2 as pdf
    from faster_whisper.audio import decode_audio

    from ultron.korean_hud import Hud
    from ultron.server import korean_config as cfg
    from ultron.server import korean_speaker as speaker
    from ultron.server import korean_voice as voice
    from ultron.server.korean_extract import units
    from ultron.server.korean_memory import Memory
    from ultron.server.korean_schedule import Agenda

    assert all(
        p.is_relative_to(folder)
        for p in (cfg.FILE, Memory().path, Agenda().path, speaker.PROFILE)
    )
    root = tk.Tk()
    app = Hud(root)

    def wait(condition, seconds=90):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not condition():
            root.update()
            time.sleep(0.012)
        root.update()
        assert condition()

    try:
        app.initialize()
        wait(lambda: not app.checker.is_alive())
        assert app.tray and app.orb.visible and app.orb.frames
        write("HUD / tray / orb OK")
        from ultron.server import korean_pc as pc

        # A count, not an assert: a clean PC has none. 0 on a PC with programs means the scan broke.
        write(f"installed programs offered: {len(pc.APPS) - len(pc.CORE)}")
        app.open_settings()
        w = app.dialog
        w.fields["read"].set(False)
        w.save.invoke()
        w.save.invoke()
        assert not app.dialog and not cfg.load() and not cfg.OPTIONS["read"]
        write("settings OK")
        app.start("대한민국의 수도를 한 단어로 알려 줘.")
        wait(lambda: not app.busy, 150)
        assert "서울" in app.log.get("1.0", "end")
        write("Qwen OK")
        app.memory.propose("저장", "이름", "시험용")
        app.memory.decide(app.memory.pending, True)
        assert Memory().rows[0][1] == "시험용"
        write("memory DPAPI OK")
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as z:
            z.writestr(
                "word/document.xml",
                '<document xmlns="w"><body><p><t>시험</t></p></body></document>',
            )
        assert "시험" in str(list(units(".docx", stream.getvalue())))
        doc = pdf.PdfDocument.new()
        doc.new_page(200, 100).close()
        stream = io.BytesIO()
        doc.save(stream)
        doc.close()
        assert len(list(units(".pdf", stream.getvalue()))) == 1
        write("DOCX / PDF OK")
        data = folder / "sample"
        data.mkdir()
        (data / "회의록.txt").write_text(
            "별빛 프로젝트의 다음 회의는 2099년 3월 12일 오후 3시입니다.",
            encoding="utf8",
        )
        app.library.add(data)
        app.library.index()
        assert app.library.search("별빛", "keyword")
        from ultron.server.korean_docs import embed

        assert len(embed(["별빛"])) == 1
        result = app.library.answer("회의록에서 별빛 프로젝트의 다음 회의는 언제야?")
        assert "2099" in result and "[1]" in result
        write("RAG / bge-m3 OK")
        wav = folder / "synthetic.wav"
        voice.speak(speaker.LINES[0], wav)
        audio = decode_audio(str(wav))
        assert "오늘" in voice.transcribe(audio)
        assert speaker.embedding(audio).shape == (256,)
        write("Heami / Whisper / WeSpeaker OK")
        app.start("5초 시험 타이머 시작해 줘")
        wait(lambda: app.dialog)
        app.dialog.yes.invoke()
        wait(lambda: app.notifications.popup, 12)
        assert next(iter(Agenda().rows.values())).unread
        write("timer / popup / reload OK")
    finally:
        app.close()
    assert not app.agenda.thread.is_alive()
    write("shutdown OK")


if __name__ == "__main__":
    import multiprocessing

    multiprocessing.freeze_support()
    if "--self-test" in sys.argv:
        import traceback

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf8",
            prefix="OpenUltron-check-",
            suffix=".txt",
            delete=False,
        ) as f:

            def log(message):
                print(message, file=f, flush=True)

            try:
                with tempfile.TemporaryDirectory() as temp:
                    check(Path(temp), log)
            except Exception as exc:
                for frame in traceback.extract_tb(exc.__traceback__):
                    log(f"{Path(frame.filename).name} {frame.lineno}")
                log(type(exc).__name__)
                sys.exit(1)
    else:
        from ultron.korean_hud import main

        main()
