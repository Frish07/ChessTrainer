import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
import tempfile
import unittest
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEventLoop,QTimer
import chess
from trainer.ui import Window
from trainer.core import GameStore

class DesktopTest(unittest.TestCase):
    def test_move_review_and_archive(self):
        app=QApplication.instance() or QApplication([])
        with tempfile.TemporaryDirectory() as d:
            w=Window(GameStore(Path(d)/"db.sqlite3"));w.show()
            try:
                w.click_square(chess.E2);w.click_square(chess.E4)
                worker=w.worker
                self.assertIsNotNone(worker)
                loop=QEventLoop();worker.finished.connect(loop.quit)
                QTimer.singleShot(30000,loop.quit);loop.exec()
                app.processEvents()
                self.assertIsNone(w.worker)
                self.assertEqual(len(w.board.move_stack),2)
                self.assertEqual(len(w.reviews),2)
                w.save_game();self.assertEqual(w.history.count(),1)
                w.history.setCurrentRow(0);w.open_archive()
                w.navigate(1);self.assertEqual(w.view_ply,1)
                self.assertEqual(w.shown_board().piece_at(chess.E4).symbol(),"P")
            finally:w.close()
