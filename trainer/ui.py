"""PySide6 chess desktop with a local character coach and an archive viewer."""
from __future__ import annotations

import sys
import chess
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QListWidget, QMainWindow, QMessageBox, QPushButton,
    QSplitter, QVBoxLayout, QWidget)

from .core import Analyst, GameStore, commentary


GLYPHS = {"P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
          "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚"}
LIGHT, DARK = "#e9e2d3", "#77928a"
SELECTED, TARGET = "#e9bc57", "#b8ce92"


class EngineWorker(QThread):
    finished_move = Signal(str, str)
    def __init__(self, board, engine_path, depth, nodes):
        super().__init__()
        self.board = board.copy(stack=True)
        self.engine_path, self.depth, self.nodes = engine_path, depth, nodes

    def run(self):
        analyst = None
        try:
            analyst = Analyst(path=self.engine_path, depth=self.depth, nodes=self.nodes)
            candidates = analyst.candidates(self.board, 1)
            if candidates:
                self.finished_move.emit(candidates[0][0].uci(), "")
            else:
                self.finished_move.emit("", "No legal moves")
        except Exception as error:
            self.finished_move.emit("", str(error))
        finally:
            if analyst:
                analyst.close()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Chess Trainer · FrishFish")
        self.resize(1190, 800)
        self.board = chess.Board()
        self.store = GameStore()
        self.analyst = Analyst(depth=9, nodes=50000)
        self.reviews = []
        self.selected = None
        self.view_ply = None
        self.archived = False
        self.worker = None
        self.make_ui()
        self.refresh()

    def make_ui(self):
        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(18)

        left = QVBoxLayout()
        heading = QLabel("♟  CHESS TRAINER")
        heading.setObjectName("header")
        left.addWidget(heading)
        self.board_grid = QGridLayout()
        self.board_grid.setSpacing(0)
        self.squares = []
        for rank in range(7, -1, -1):
            row = []
            for file in range(8):
                square = chess.square(file, rank)
                b = QPushButton("")
                b.setMinimumSize(66, 66)
                b.setSizePolicy(b.sizePolicy().Policy.Expanding, b.sizePolicy().Policy.Expanding)
                b.clicked.connect(lambda checked=False, s=square: self.click_square(s))
                self.board_grid.addWidget(b, 7-rank, file)
                row.append(b)
            self.squares.append(row)
        left.addLayout(self.board_grid, 1)
        controls = QHBoxLayout()
        for title, action in [("Новая партия", self.new_game),
                              ("◀", self.back), ("▶", self.forward),
                              ("Сохранить", self.save_game)]:
            btn = QPushButton(title)
            btn.clicked.connect(action)
            controls.addWidget(btn)
        left.addLayout(controls)
        layout.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(12)
        self.coach_face = QLabel("👨🏻‍🏫")
        self.coach_face.setAlignment(Qt.AlignCenter)
        self.coach_face.setObjectName("face")
        right.addWidget(self.coach_face)
        right.addWidget(QLabel("ВАШ ТРЕНЕР"))
        self.coach = QLabel("Привет! Сделай первый ход — я помогу его разобрать.")
        self.coach.setWordWrap(True)
        self.coach.setAlignment(Qt.AlignTop)
        self.coach.setObjectName("coach")
        right.addWidget(self.coach)
        self.level = QComboBox()
        self.level.addItems(["Новичок", "Любитель", "Продвинутый"])
        right.addWidget(self.level)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        right.addWidget(QLabel("ХОДЫ ПАРТИИ"))
        self.moves = QListWidget()
        self.moves.itemClicked.connect(self.review_selected)
        right.addWidget(self.moves, 2)
        right.addWidget(QLabel("АРХИВ ПАРТИЙ"))
        self.history = QListWidget()
        right.addWidget(self.history, 1)
        actions = QHBoxLayout()
        open_button = QPushButton("Открыть")
        open_button.clicked.connect(self.open_archive)
        delete_button = QPushButton("Удалить")
        delete_button.clicked.connect(self.delete_archive)
        actions.addWidget(open_button)
        actions.addWidget(delete_button)
        right.addLayout(actions)
        self.reload_archive()
        layout.addLayout(right, 2)
        self.setStyleSheet("""
        QMainWindow, QWidget { background: #19242c; color: #e8ebea; font-size: 15px; }
        QLabel#header { font-size: 25px; font-weight: 800; color: #f2c86b; }
        QLabel#face { font-size: 62px; padding: 8px; }
        QLabel#coach { background: #273640; border: 1px solid #40535d;
                       padding: 16px; border-radius: 12px; min-height: 100px; }
        QPushButton { background: #32464e; border: none; border-radius: 6px;
                      padding: 9px; color: #f5f4ed; }
        QPushButton:hover { background: #49606a; }
        QListWidget, QComboBox { background: #223039; border: 1px solid #41565b;
                                 border-radius: 6px; padding: 6px; }
        """)

    def shown_board(self):
        if self.view_ply is None:
            return self.board
        board = chess.Board()
        for move in self.board.move_stack[:self.view_ply]:
            board.push(move)
        return board

    def refresh(self):
        shown = self.shown_board()
        legal_targets = set()
        if self.selected is not None and not self.archived and self.view_ply is None:
            legal_targets = {m.to_square for m in self.board.legal_moves if m.from_square == self.selected}
        for ri, rank in enumerate(range(7, -1, -1)):
            for fi in range(8):
                sq = chess.square(fi, rank)
                piece = shown.piece_at(sq)
                button = self.squares[ri][fi]
                button.setText(GLYPHS.get(piece.symbol(), "") if piece else "")
                button.setFont(QFont("Segoe UI Symbol", 34))
                color = SELECTED if sq == self.selected else TARGET if sq in legal_targets else LIGHT if (fi + rank) % 2 else DARK
                foreground = "#131b20" if piece and piece.color == chess.BLACK else "#fffdfa"
                button.setStyleSheet(f"QPushButton {{ background:{color}; color:{foreground}; border-radius:0px; padding:0px; }}")
        self.moves.clear()
        b = chess.Board()
        for index, m in enumerate(self.board.move_stack):
            san = b.san(m)
            label = f"{index // 2 + 1}{'.' if index % 2 == 0 else '...'} {san}"
            self.moves.addItem(label)
            b.push(m)
        if self.view_ply is not None and self.view_ply > 0:
            self.moves.setCurrentRow(self.view_ply - 1)
        result = self.board.result(claim_draw=True)
        self.status.setText(f"Ход: {'белые' if shown.turn else 'чёрные'} · Результат: {result}"
                            + (" · Просмотр партии" if self.view_ply is not None else ""))

    def click_square(self, square):
        if self.archived or self.view_ply is not None or self.board.is_game_over(claim_draw=True) or not self.board.turn or self.worker:
            return
        piece = self.board.piece_at(square)
        if self.selected is None:
            if piece and piece.color == chess.WHITE:
                self.selected = square
        else:
            candidates = [m for m in self.board.legal_moves
                          if m.from_square == self.selected and m.to_square == square]
            if candidates:
                move = next((m for m in candidates if m.promotion == chess.QUEEN), candidates[0])
                self.selected = None
                self.play_move(move)
                if not self.board.is_game_over(claim_draw=True):
                    self.start_engine()
            else:
                self.selected = square if piece and piece.color == chess.WHITE else None
        self.refresh()

    def play_move(self, move):
        before = self.board.copy(stack=True)
        try:
            review = commentary(before, move, self.analyst, self.level.currentText())
        except Exception as error:
            review = {"ply": before.ply() + 1, "san": before.san(move),
                      "grade": "Без анализа", "comment": f"Анализ недоступен: {error}", "loss": None}
        self.board.push(move)
        self.reviews.append(review)
        self.coach.setText(f"{review['grade']}: {review['san']}\n\n{review['comment']}")
        self.refresh()
        if self.board.is_game_over(claim_draw=True):
            self.coach.setText(self.coach.text() + f"\n\nПартия завершена: {self.board.result(claim_draw=True)}")
            self.save_game()

    def start_engine(self):
        self.coach.setText(self.coach.text() + "\n\nСоперник думает…")
        self.worker = EngineWorker(self.board, self.analyst.path, 9, 50000)
        self.worker.finished_move.connect(self.engine_move)
        self.worker.start()

    def engine_move(self, uci, error):
        worker = self.worker
        self.worker = None
        if error:
            self.coach.setText(f"Ошибка движка: {error}")
        elif uci:
            move = chess.Move.from_uci(uci)
            if move in self.board.legal_moves:
                self.play_move(move)
        if worker:
            worker.deleteLater()
        self.refresh()

    def new_game(self):
        if self.worker:
            return
        self.board = chess.Board()
        self.reviews = []
        self.view_ply = None
        self.archived = False
        self.selected = None
        self.coach.setText("Новая партия! Играешь белыми. Выбери фигуру, затем поле назначения.")
        self.refresh()

    def save_game(self):
        if not self.board.move_stack:
            return
        game_id = self.store.save(self.board, self.reviews)
        self.reload_archive()
        self.status.setText(f"Партия #{game_id} сохранена в SQLite.")

    def reload_archive(self):
        self.history.clear()
        for game_id, created, white, black, result in self.store.list_games():
            self.history.addItem(f"#{game_id} · {created[:10]} · {result}")
            self.history.item(self.history.count() - 1).setData(Qt.UserRole, game_id)

    def selected_archive_id(self):
        item = self.history.currentItem()
        return item.data(Qt.UserRole) if item else None

    def open_archive(self):
        if self.worker:
            return
        game_id = self.selected_archive_id()
        if game_id is None:
            return
        try:
            game, rows = self.store.load(game_id)
            self.board = game.end().board()
            self.reviews = [{"ply": ply, "san": san, "grade": grade,
                             "comment": comment, "loss": loss}
                            for ply, san, grade, comment, loss in rows]
            self.archived = True
            self.view_ply = 0
            self.selected = None
            self.coach.setText(f"Открыта партия #{game_id}. Листай ходы стрелками.")
            self.refresh()
        except (ValueError, KeyError) as error:
            QMessageBox.warning(self, "Ошибка", str(error))

    def delete_archive(self):
        game_id = self.selected_archive_id()
        if game_id is None:
            return
        if QMessageBox.question(self, "Удалить", f"Удалить партию #{game_id}?") == QMessageBox.Yes:
            self.store.delete(game_id)
            self.reload_archive()

    def review_selected(self, item):
        self.view_ply = self.moves.row(item) + 1
        self.selected = None
        for review in self.reviews:
            if review["ply"] == self.view_ply:
                self.coach.setText(f"{review['grade']}: {review['san']}\n\n{review['comment']}")
                break
        self.refresh()

    def back(self):
        if self.worker:
            return
        self.view_ply = max(0, (len(self.board.move_stack) if self.view_ply is None else self.view_ply) - 1)
        self.selected = None
        self.refresh()

    def forward(self):
        if self.view_ply is None:
            return
        self.view_ply += 1
        if self.view_ply >= len(self.board.move_stack):
            self.view_ply = len(self.board.move_stack) if self.archived else None
        self.selected = None
        self.refresh()

    def closeEvent(self, event):
        if self.worker:
            self.worker.wait()
        self.analyst.close()
        self.store.db.close()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = Window()
    window.show()
    sys.exit(app.exec())
