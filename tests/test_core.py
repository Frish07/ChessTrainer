import tempfile
import unittest
from pathlib import Path
import chess
from trainer.core import GameStore, Analyst, commentary

class Tests(unittest.TestCase):
    def test_database_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            store = GameStore(Path(directory) / "test.sqlite3")
            board = chess.Board()
            board.push_san("e4")
            game_id = store.save(board, [])
            game, reviews = store.load(game_id)
            self.assertEqual(list(game.mainline_moves()), board.move_stack)
            store.delete(game_id)
            self.assertEqual(store.list_games(), [])
            store.db.close()

    def test_native_legal(self):
        from trainer.native import Search
        board = chess.Board()
        result = Search(nodes=20000).run(board, depth=2)
        self.assertIn(chess.Move.from_uci(result["move"]), board.legal_moves)

if __name__ == "__main__":
    unittest.main()
