"""Position analysis, deterministic coaching and SQLite persistence."""
from __future__ import annotations

import os
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import chess
import chess.engine
import chess.pgn

from .native import Search

DATA = Path.home() / ".chesstrainer" / "games.sqlite3"
PIECE_NAME = {chess.PAWN: "пешка", chess.KNIGHT: "конь", chess.BISHOP: "слон", chess.ROOK: "ладья", chess.QUEEN: "ферзь", chess.KING: "король"}
VALUES = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


class GameStore:
    def __init__(self, path=DATA):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS games (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          created_at TEXT NOT NULL,
          white TEXT NOT NULL,
          black TEXT NOT NULL,
          result TEXT NOT NULL,
          pgn TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS move_reviews (
          game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
          ply INTEGER NOT NULL,
          san TEXT NOT NULL,
          grade TEXT NOT NULL,
          comment TEXT NOT NULL,
          centipawn_loss INTEGER,
          PRIMARY KEY(game_id, ply)
        );
        """)

    def save(self, board: chess.Board, reviews: list[dict], white="You", black="FrishFish") -> int:
        game = chess.pgn.Game.from_board(board)
        game.headers["White"] = white
        game.headers["Black"] = black
        game.headers["Result"] = board.result(claim_draw=True)
        game.headers["Date"] = datetime.now().strftime("%Y.%m.%d")
        pgn = str(game)
        with self.db:
            cur = self.db.execute("INSERT INTO games(created_at,white,black,result,pgn) VALUES (?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(), white, black, game.headers["Result"], pgn))
            game_id = cur.lastrowid
            self.db.executemany("INSERT INTO move_reviews VALUES (?,?,?,?,?,?)",
                [(game_id, item["ply"], item["san"], item["grade"], item["comment"], item.get("loss"))
                 for item in reviews])
        return game_id

    def list_games(self):
        return self.db.execute("SELECT id, created_at, white, black, result FROM games ORDER BY id DESC").fetchall()

    def load(self, game_id):
        row = self.db.execute("SELECT pgn FROM games WHERE id=?", (game_id,)).fetchone()
        if row is None:
            raise KeyError(game_id)
        import io
        game = chess.pgn.read_game(io.StringIO(row[0]))
        if game is None or game.errors:
            raise ValueError("Invalid saved PGN")
        reviews = self.db.execute("SELECT ply,san,grade,comment,centipawn_loss FROM move_reviews WHERE game_id=? ORDER BY ply", (game_id,)).fetchall()
        return game, reviews

    def delete(self, game_id):
        with self.db:
            self.db.execute("DELETE FROM games WHERE id=?", (game_id,))


def _score(score: chess.engine.PovScore, color: chess.Color) -> int:
    return score.pov(color).score(mate_score=100000)


class Analyst:
    def __init__(self, path: str | None = None, depth=10, nodes=100000):
        self.depth, self.nodes = depth, nodes
        self.path = path or os.environ.get("FRISHFISH_ENGINE") or shutil.which("frishfish") or shutil.which("stockfish")
        self.engine = None
        if self.path:
            try:
                self.engine = chess.engine.SimpleEngine.popen_uci(self.path, timeout=10)
                if "FrishFish Mode" in self.engine.options:
                    self.engine.configure({"FrishFish Mode": "Deep_Analysis"})
            except (OSError, chess.engine.EngineError, TimeoutError):
                self.engine = None

    def candidates(self, board: chess.Board, count=3) -> list[tuple[chess.Move, int, str]]:
        if board.is_game_over(claim_draw=True):
            return []
        if self.engine:
            try:
                lines = self.engine.analyse(board, chess.engine.Limit(depth=self.depth, nodes=self.nodes), multipv=min(count, board.legal_moves.count()))
                return [(line["pv"][0], _score(line["score"], board.turn), board.variation_san(line["pv"][:5]))
                        for line in lines if line.get("pv")]
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                pass
        # Fallback uses the actual search algorithm from Frish07/Chess, not random moves.
        root = Search(nodes=self.nodes).run(board, depth=min(self.depth, 4))
        move = chess.Move.from_uci(root["move"])
        return [(move, root["cp"] if root["cp"] is not None else (100000 if root["mate"] and root["mate"] > 0 else -100000), root["pv"])]

    def evaluate_move(self, before: chess.Board, move: chess.Move):
        """Compare pre-move best line to actual move, both from mover's perspective."""
        lines = self.candidates(before)
        best = lines[0] if lines else None
        best_move = best[0] if best else None
        best_score = best[1] if best else None
        after = before.copy(stack=True)
        after.push(move)
        if self.engine:
            try:
                result = self.engine.analyse(after, chess.engine.Limit(depth=self.depth, nodes=self.nodes))
                actual_score = _score(result["score"], before.turn)
            except (chess.engine.EngineError, chess.engine.EngineTerminatedError, OSError):
                actual_score = None
        else:
            result = Search(nodes=self.nodes).run(after, depth=min(self.depth, 4)) if not after.is_game_over(claim_draw=True) else None
            if after.is_checkmate():
                actual_score = 100000
            elif after.is_game_over(claim_draw=True):
                actual_score = 0
            elif result:
                actual_score = -(result["cp"] if result["cp"] is not None else (100000 if result["mate"] and result["mate"] > 0 else -100000))
            else:
                actual_score = None
        loss = max(0, best_score - actual_score) if best_score is not None and actual_score is not None else None
        return best_move, best_score, actual_score, loss, lines

    def close(self):
        if self.engine:
            self.engine.quit()
            self.engine = None


def _fork(board: chess.Board, move: chess.Move) -> str | None:
    piece = board.piece_at(move.to_square)
    if not piece:
        return None
    targets = [sq for sq in board.attacks(move.to_square) if board.piece_at(sq)
               and board.color_at(sq) != piece.color
               and board.piece_type_at(sq) != chess.KING
               and VALUES[board.piece_type_at(sq)] >= VALUES[piece.piece_type]]
    if len(targets) >= 2:
        names = ", ".join(chess.square_name(s) for s in targets[:3])
        return f"Фигура атакует сразу несколько целей ({names}) — возможная вилка или двойное нападение."
    return None


def commentary(before: chess.Board, move: chess.Move, analyst: Analyst, level="Новичок") -> dict:
    if move not in before.legal_moves:
        raise ValueError("Illegal move")
    san = before.san(move)
    was_capture = before.is_capture(move)
    was_castle = before.is_castling(move)
    moving = before.piece_at(move.from_square)
    captured = before.piece_at(move.to_square)
    if before.is_en_passant(move):
        captured = chess.Piece(chess.PAWN, not before.turn)
    best_move, best_score, actual_score, loss, lines = analyst.evaluate_move(before, move)
    after = before.copy(stack=True)
    after.push(move)
    best_san = before.san(best_move) if best_move else None

    if after.is_checkmate():
        grade = "Мат"
    elif best_move == move or loss == 0:
        grade = "Лучший"
    elif loss is None:
        grade = "Не определено"
    elif loss <= 20:
        grade = "Отличный"
    elif loss <= 50:
        grade = "Хороший"
    elif loss <= 100:
        grade = "Неточность"
    elif loss <= 200:
        grade = "Ошибка"
    else:
        grade = "Зевок"

    reasons = []
    if was_capture and captured:
        reasons.append(f"Взята фигура: {PIECE_NAME[captured.piece_type]} на {chess.square_name(move.to_square)}.")
    if was_castle:
        reasons.append("Рокировка уводит короля с центральных линий и подключает ладью.")
    if before.is_en_passant(move):
        reasons.append("Это взятие на проходе.")
    if move.promotion:
        reasons.append(f"Пешка превращается в {PIECE_NAME[move.promotion]}.")
    if after.is_checkmate():
        reasons.append("Король соперника получил мат: легальных защит нет.")
    elif after.is_check():
        reasons.append("Ход объявляет шах и требует ответа.")
    fork = _fork(after, move)
    if fork:
        reasons.append(fork)
    if move.to_square in [chess.D4, chess.E4, chess.D5, chess.E5]:
        reasons.append(f"Фигура занимает центральное поле {chess.square_name(move.to_square)}.")
    if moving.piece_type in (chess.KNIGHT, chess.BISHOP) and before.fullmove_number <= 10:
        reasons.append("Развивается лёгкая фигура.")
    if loss is not None and loss >= 50 and best_move != move:
        reasons.append(f"Потеря по оценке движка: примерно {loss / 100:.2f} пешки.")
    if best_move and best_move != move:
        reasons.append(f"Сильнейшая найденная альтернатива: {best_san}.")
    if not reasons:
        reasons.append("Движок не выявил в этом ходе отдельного подтверждённого тактического мотива.")
    if level == "Новичок":
        reasons = reasons[:3]
    elif level == "Продвинутый":
        if lines:
            reasons.append(f"Основной вариант поиска: {lines[0][2]}.")
        reasons.append(f"Оценка до хода: {best_score}; после: {actual_score} сантипешек с точки зрения ходившего." if best_score is not None and actual_score is not None else "Полная числовая оценка недоступна.")
    return {"san": san, "grade": grade, "comment": " ".join(reasons),
            "loss": loss, "best": best_san, "ply": before.ply() + 1}
