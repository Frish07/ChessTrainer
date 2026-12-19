import os
import tempfile
import unittest
from pathlib import Path
import chess
from trainer.core import Analyst,GameStore
from trainer.review import review_move,review_game,evidence,Line
from trainer.report import generate_report,summary

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.analyst=Analyst(depth=3,nodes=20000)
    def tearDown(self):
        self.analyst.close()
    def test_comparable_root_and_legal_pvs(self):
        b=chess.Board()
        r=review_move(b,b.parse_san("e4"),self.analyst)
        self.assertEqual(r["actual"]["uci"][0],"e2e4")
        for l in [r["actual"]]+r["alternatives"]:
            self.assertEqual(l["depth"],r["actual"]["depth"])
            copy=b.copy()
            for u in l["uci"]:copy.push_uci(u)
        self.assertGreaterEqual(r["loss"],0)
        self.assertTrue(any(x["kind"]=="center" for x in r["motifs"]))
    def test_mate_not_centipawns(self):
        b=chess.Board()
        for san in ("f3","e5","g4"):b.push_san(san)
        r=review_move(b,b.parse_san("Qh4#"),self.analyst)
        self.assertEqual(r["grade"],"Мат")
        self.assertIsNone(r["loss"])
        self.assertEqual(r["actual"]["mate"],1)
    def test_pin(self):
        b=chess.Board("4k3/4n3/8/8/8/8/R7/4K3 w - - 0 1")
        m=b.parse_san("Re2")
        facts=evidence(b,Line([m],50,None,3))
        self.assertIn("pin",[x[0] for x in facts])
    def test_fork_and_consequence(self):
        # Concrete knight fork fixture: d5 to c7.
        b=chess.Board("4k3/8/8/1q1N4/8/8/8/4K3 w - - 0 1")
        m=b.parse_san("Nc7+")
        line=[m];after=b.copy();after.push(m)
        reply=after.parse_san("Kd8");line.append(reply);after.push(reply)
        line.append(after.parse_san("Nxb5"))
        kinds=[x[0] for x in evidence(b,Line(line,500,None,3))]
        self.assertIn("double_attack",kinds);self.assertIn("fork_payoff",kinds)
    def test_review_persistence_and_report(self):
        b=chess.Board()
        for san in ("e4","e5"):b.push_san(san)
        rows=review_game(b,self.analyst,"Продвинутый")
        with tempfile.TemporaryDirectory() as d:
            store=GameStore(Path(d)/"db.sqlite3")
            try:
                gid=store.save(b,rows)
                store.save(b,rows,game_id=gid)
                self.assertEqual(len(store.list_games()),1)
                self.assertEqual(store.load_details(gid),rows)
                path=generate_report(b,rows,d)
                self.assertIn("application/json",path.read_text(encoding="utf-8"))
                self.assertEqual(summary(rows)["white"]["moves"],1)
                store.delete(gid);self.assertEqual(store.load_details(gid),[])
            finally:
                store.db.close()

if __name__=="__main__":unittest.main()

class UciIntegration(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CHESS_TEST_UCI"),"Optional UCI executable not configured")
    def test_uci_outside_top_three(self):
        a=Analyst(path=os.environ["CHESS_TEST_UCI"],depth=8,nodes=100000)
        try:
            b=chess.Board()
            r=review_move(b,b.parse_san("a3"),a)
            self.assertEqual(r["actual"]["uci"][0],"a2a3")
            self.assertTrue(all(x["depth"]==r["actual"]["depth"] for x in r["alternatives"]))
        finally:a.close()
