"""End-to-end diagnostic for the extracted single-file Windows build."""
import json
import os
from pathlib import Path
import tempfile
import traceback

def self_test(output):
    output=Path(output).resolve()
    results={}
    try:
        # Force the embedded paths, never a build-tool executable on PATH.
        for key in ("FRISHFISH_ENGINE","CHESS_STATS","CHESS_SPEECH"):
            os.environ.pop(key,None)
        os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
        import chess
        from PySide6.QtWidgets import QApplication
        from PySide6.QtCore import QEventLoop,QTimer
        from .runtime import FROZEN,helper,run_helper
        from .core import Analyst,GameStore
        from .ui import Window
        from .report import generate_report,summary
        if not FROZEN: raise RuntimeError("Not a frozen executable")
        for key in ("engine","stats","speech"):
            path=helper(key)
            if path is None or not path.is_file():
                raise RuntimeError(f"Missing embedded {key}")
        a=Analyst(depth=8,nodes=100000)
        try:
            if not a.engine or "FrishFish Mode" not in a.engine.options:
                raise RuntimeError("Bundled engine is not FrishFish")
            results["engine"]=a.name
            assert a.candidates(chess.Board(),1)
        finally:a.close()
        probe=run_helper(helper("speech"),["--probe"],capture_output=True,text=True,timeout=45,check=True)
        assert "SpeechSynthesizer" in probe.stdout
        results["speech_runtime"]="ok (audio playback not required)"
        app=QApplication([])
        with tempfile.TemporaryDirectory() as d:
            window=Window(GameStore(Path(d)/"games.sqlite3"))
            window.show();app.processEvents()
            try:
                # The actual GUI worker plays both moves using the bundled engine.
                window.click_square(chess.E2);window.click_square(chess.E4)
                worker=window.worker
                assert worker is not None
                loop=QEventLoop();worker.finished.connect(loop.quit)
                QTimer.singleShot(90000,loop.quit);loop.exec();app.processEvents()
                if window.worker or len(window.board.move_stack)!=2:
                    raise RuntimeError("Game did not complete: "+window.coach.text())
                assert len(window.reviews)==2
                window.save_game();assert window.history.count()==1
                window.history.setCurrentRow(0);window.open_archive();window.navigate(1)
                assert window.shown_board().piece_at(chess.E4).symbol()=="P"
                results["gui_sqlite"]="ok"
                report=generate_report(window.board,window.reviews,d)
                assert report.is_file() and "application/json" in report.read_text(encoding="utf-8")
                raw=run_helper(helper("stats"),input=json.dumps(window.reviews),capture_output=True,text=True,encoding="utf-8",timeout=10,check=True)
                assert json.loads(raw.stdout)==summary(window.reviews)
                results["go_and_html_report"]="ok"
                assert all(not icon.isNull() for icon in window.icons.values())
            finally: window.close()
        results["ok"]=True
    except Exception:
        results["ok"]=False;results["error"]=traceback.format_exc()
    output.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding="utf-8")
    return 0 if results["ok"] else 1
