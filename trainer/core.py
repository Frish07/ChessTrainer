"""Position analysis, deterministic coaching and SQLite persistence."""
from __future__ import annotations

import json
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

        columns = {r[1] for r in self.db.execute("PRAGMA table_info(move_reviews)")}
        if "details" not in columns:
            with self.db:
                self.db.execute("ALTER TABLE move_reviews ADD COLUMN details TEXT")

    def save(self, board: chess.Board, reviews: list[dict], white="You", black="FrishFish", game_id=None) -> int:
        game = chess.pgn.Game.from_board(board)
        game.headers["White"] = white
        game.headers["Black"] = black
        game.headers["Result"] = board.result()
        game.headers["Date"] = datetime.now().strftime("%Y.%m.%d")
        pgn = str(game)
        with self.db:
            if game_id is None:
                cur = self.db.execute("INSERT INTO games(created_at,white,black,result,pgn) VALUES (?,?,?,?,?)",
                    (datetime.now(timezone.utc).isoformat(), white, black, game.headers["Result"], pgn))
                game_id = cur.lastrowid
            else:
                self.db.execute("UPDATE games SET result=?,pgn=? WHERE id=?", (game.headers["Result"],pgn,game_id))
                self.db.execute("DELETE FROM move_reviews WHERE game_id=?", (game_id,))
            self.db.executemany("INSERT INTO move_reviews(game_id,ply,san,grade,comment,centipawn_loss,details) VALUES (?,?,?,?,?,?,?)",
                [(game_id,item["ply"],item["san"],item["grade"],item["comment"],item.get("loss"),json.dumps(item,ensure_ascii=False)) for item in reviews])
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

    def load_details(self, game_id):
        rows = self.db.execute("SELECT ply,san,grade,comment,centipawn_loss,details FROM move_reviews WHERE game_id=? ORDER BY ply",(game_id,)).fetchall()
        return [json.loads(d) if d else dict(ply=p,san=s,grade=g,comment=c,loss=l) for p,s,g,c,l,d in rows]

    def delete(self, game_id):
        with self.db:
            self.db.execute("DELETE FROM games WHERE id=?", (game_id,))


from .review import native_lines, uci_lines, review_move

class Analyst:
    def __init__(self, path=None, depth=10, nodes=100000):
        self.depth, self.nodes = depth, nodes
        bundled = Path(__file__).resolve().parents[1] / "engine" / "Chess" / "frishfish" / ".build" / ("enhanced.exe" if os.name=="nt" else "enhanced")
        self.path = path or os.environ.get("FRISHFISH_ENGINE") or (str(bundled) if bundled.is_file() else None) or shutil.which("frishfish")
        self.engine = None
        self.name = "Chess/native.py"
        if self.path:
            self.engine = chess.engine.SimpleEngine.popen_uci(self.path, timeout=15)
            try:
                opts = self.engine.options
                if "FrishFish Mode" in opts:
                    self.engine.configure({"FrishFish Mode": "Classic"})
                if "Threads" in opts:
                    self.engine.configure({"Threads": 1})
                if "Hash" in opts:
                    self.engine.configure({"Hash": 32})
                self.name = self.engine.id.get("name", "UCI")
            except Exception:
                self.engine.quit()
                raise

    def lines(self, board, played=None, count=3):
        if self.engine:
            return uci_lines(self.engine, board,self.depth,self.nodes,played,count)
        return native_lines(board,self.depth,self.nodes)

    def candidates(self, board, count=3):
        return [(l.moves[0],l.rank,board.variation_san(l.moves)) for l in self.lines(board,count=count)[:count]]

    def close(self):
        if self.engine:
            self.engine.quit()
            self.engine = None

commentary = review_move
