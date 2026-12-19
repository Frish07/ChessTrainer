"""Standalone search for standard chess. Scores are relative to the side to move."""
from collections import Counter
from random import Random

import chess

MATE, INF = 30000, 32000
VALUE = (0, 100, 320, 335, 500, 930, 0)
_rng = Random(107)
Z = [_rng.getrandbits(64) for _ in range(768 + 1 + 16 + 8)]


def zobrist(b):
    h = Z[768] if b.turn else 0
    rights = sum(1 << i for i, sq in enumerate((0, 7, 56, 63))
                 if b.castling_rights & (1 << sq))
    h ^= Z[769 + rights]
    if b.has_legal_en_passant():
        h ^= Z[785 + chess.square_file(b.ep_square)]
    for color in chess.COLORS:
        for piece in chess.PIECE_TYPES:
            base = 64 * (6 * color + piece - 1)
            for sq in chess.scan_forward(b.pieces_mask(piece, color)):
                h ^= Z[base + sq]
    return h


def evaluate(b):
    total = 0
    for color in chess.COLORS:
        score = 30 if len(b.pieces(chess.BISHOP, color)) >= 2 else 0
        for sq in chess.scan_forward(b.occupied_co[color]):
            piece = b.piece_type_at(sq)
            rank = sq // 8 if color else 7 - sq // 8
            center = 14 - abs(2 * rank - 7) - abs(2 * (sq % 8) - 7)
            score += VALUE[piece]
            if piece == chess.PAWN:
                score += 6 * rank + center
            elif piece in (chess.KNIGHT, chess.BISHOP):
                score += 4 * center
            elif piece == chess.KING:
                score += center * (-2 if b.queens else 3)
        total += score if color == b.turn else -score
    return total


def adjust(score, ply):
    # Store mate distance relative to this position, independent of root ply.
    if abs(score) < MATE - 512:
        return score
    return score + (ply if score > 0 else -ply)


class Search:
    def __init__(self, nodes=50000, selective=True):
        self.limit = nodes
        self.selective = selective
        self.tt = {}
        self.stats = Counter()

    def run(self, board, depth=6):
        if not board.is_valid() or board.chess960 or depth < 1 or self.limit < 1:
            raise ValueError("Expected standard chess and positive limits")
        b = board.copy()
        self.stats.clear()
        self.tt.clear()
        outcome = b.outcome()
        if outcome:
            return dict(move=None, result=outcome.result())
        line = [next(iter(b.legal_moves))]
        score = None
        completed = 0
        for d in range(1, depth + 1):
            try:
                value, pv = self.search(b, d, -INF, INF, 0)
            except TimeoutError:
                break
            score, line, completed = value, pv, d
            if abs(score) >= MATE - d:
                break
        mate = None
        if score is not None and abs(score) > MATE - 512:
            mate = ((MATE - abs(score) + 1) // 2) * (1 if score > 0 else -1)
        return dict(move=line[0].uci(), san=b.san(line[0]), pv=b.variation_san(line),
                    depth=completed, cp=None if mate else score, mate=mate,
                    stats=dict(self.stats))

    def search(self, b, depth, alpha, beta, ply, artificial=False):
        if self.stats["nodes"] >= self.limit:
            raise TimeoutError
        self.stats["nodes"] += 1
        check = b.is_check()
        if b.is_insufficient_material():
            return 0, []
        if not artificial and ply and (b.halfmove_clock >= 100 or
                                       (b.halfmove_clock >= 8 and b.is_repetition(3))):
            return (-MATE + ply if b.is_checkmate() else 0), []
        quiet = depth <= 0
        hint = None
        original = alpha
        if quiet:
            self.stats["qnodes"] += 1
            if not check:
                if not any(b.legal_moves):
                    return 0, []
                stand = evaluate(b)
                if stand >= beta or ply >= 100:
                    return stand, []
                alpha = max(alpha, stand)
        else:
            key = (zobrist(b), b.halfmove_clock, artificial)
            entry = self.tt.get(key)
            if entry:
                stored, value, bound, pv = entry
                hint = pv[0]
                value = adjust(value, -ply)
                if stored >= depth and (bound == "exact" or
                        (bound == "lower" and value >= beta) or
                        (bound == "upper" and value <= alpha)):
                    self.stats["hits"] += 1
                    return value, pv

        moves = list(b.legal_moves)
        if not moves:
            return (-MATE + ply if check else 0), []
        if quiet and not check:
            moves = [m for m in moves if m.promotion or b.is_capture(m)]

        narrow = beta == alpha + 1
        if (self.selective and narrow and depth >= 3 and not artificial and not check
                and abs(beta) < MATE - 512 and b.halfmove_clock < 90
                and b.occupied_co[b.turn] & (b.knights | b.bishops | b.rooks | b.queens)
                and evaluate(b) >= beta):
            self.stats["null_trials"] += 1
            b.push(chess.Move.null())
            try:
                value, _ = self.search(b, depth - 3, -beta, 1 - beta, ply + 1, True)
            finally:
                b.pop()
            if -value >= beta:
                self.stats["null_cuts"] += 1
                return beta, []

        def priority(m):
            victim = b.piece_type_at(m.to_square) or int(b.is_en_passant(m))
            return (m == hint, VALUE[m.promotion or 0] + VALUE[victim],
                    -VALUE[b.piece_type_at(m.from_square)] if victim else 0)

        best = -INF if check or not quiet else stand
        line = []
        for i, move in enumerate(sorted(moves, key=priority, reverse=True)):
            reduce = (self.selective and depth >= 3 and i >= 4 and ply and not check
                      and not move.promotion and not b.is_capture(move))
            b.push(move)
            try:
                reduce = bool(reduce and not b.is_check())
                if reduce:
                    self.stats["reductions"] += 1
                # Principal variation search. Recheck promising late moves.
                if i and not quiet:
                    value, child = self.search(b, depth - 1 - int(reduce),
                                               -alpha - 1, -alpha, ply + 1, artificial)
                    if reduce and -value > alpha:
                        value, child = self.search(b, depth - 1, -alpha - 1,
                                                   -alpha, ply + 1, artificial)
                if quiet or not i or alpha < -value < beta:
                    value, child = self.search(b, depth - 1, -beta, -alpha,
                                               ply + 1, artificial)
            finally:
                b.pop()
            if -value > best:
                best, line = -value, [move] + child
            alpha = max(alpha, best)
            if alpha >= beta:
                self.stats["cutoffs"] += 1
                break
        if not quiet:
            bound = "lower" if best >= beta else "upper" if best <= original else "exact"
            if len(self.tt) < 100000 or key in self.tt:
                self.tt[key] = depth, adjust(best, ply), bound, line
        return best, line
