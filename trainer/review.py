"""Comparable root searches and evidence-backed coaching, with no network calls."""
from dataclasses import dataclass
import chess
import chess.engine
import chess.pgn
from functools import lru_cache
from pathlib import Path
from .native import Search, INF, MATE

VALUES = {1:100, 2:320, 3:330, 4:500, 5:900, 6:0}
CENTER = (chess.D4, chess.E4, chess.D5, chess.E5)

@dataclass
class Line:
    moves: list
    cp: int | None
    mate: int | None
    depth: int

    @property
    def rank(self):
        if self.mate is None:
            return self.cp
        return (100000 - abs(self.mate)) * (1 if self.mate > 0 else -1)

    def json(self, board):
        return dict(uci=[m.uci() for m in self.moves], san=board.variation_san(self.moves),
                    cp=self.cp, mate=self.mate, depth=self.depth)

def legal_pv(board, pv):
    b = board.copy()
    result = []
    for m in pv:
        if m not in b.legal_moves:
            break
        result.append(m)
        b.push(m)
    return result

def material(b, color):
    return sum(VALUES[p.piece_type] * (1 if p.color == color else -1)
               for p in b.piece_map().values())

def native_lines(board, depth, nodes):
    """Fixed-depth full-window search for every root; discard incomplete iterations."""
    roots = list(board.legal_moves)
    last = []
    if not roots:
        return last
    for d in range(1, min(depth, 4)+1):
        search = Search(nodes=max(nodes, len(roots)*20), selective=False)
        lines = []
        try:
            for m in roots:
                b = board.copy()
                b.push(m)
                if b.is_game_over():
                    score = MATE-1 if b.is_checkmate() else 0
                    pv = []
                else:
                    v, pv = search.search(b, d-1, -INF, INF, 1)
                    score = -v
                mate = None
                if abs(score) >= MATE-512:
                    mate = ((MATE-abs(score)+1)//2) * (1 if score > 0 else -1)
                lines.append(Line(legal_pv(board,[m]+pv), None if mate is not None else score, mate, d))
        except TimeoutError:
            break
        last = sorted(lines, key=lambda x:x.rank, reverse=True)
    if not last:
        raise RuntimeError("Недостаточно узлов для сравнения ходов")
    return last

def uci_lines(engine, board, depth, nodes, played=None, count=3):
    """Compare best and played on the same root. Re-run at shared completed depth."""
    def query(roots=None, d=depth, budget=nodes, n=count):
        kwargs = dict(multipv=min(n,len(roots) if roots else board.legal_moves.count()))
        if roots:
            kwargs["root_moves"] = roots
        infos = engine.analyse(board,chess.engine.Limit(depth=d,nodes=budget),**kwargs)
        lines=[]
        for info in infos:
            if not info.get("pv") or "score" not in info or info.get("upperbound") or info.get("lowerbound"):
                continue
            score=info["score"].pov(board.turn)
            lines.append(Line(legal_pv(board,info["pv"]),score.score(),score.mate(),info.get("depth",0)))
        return [l for l in lines if l.moves and l.depth>0]
    lines=query()
    if not lines:
        raise RuntimeError("Движок не вернул завершённый вариант")
    if (played and all(l.moves[0]!=played for l in lines)) or len({l.depth for l in lines})!=1:
        # Re-search selected root candidates together, at a completed shared depth.
        roots=list(dict.fromkeys([l.moves[0] for l in lines]+([played] if played else [])))
        shared=min(l.depth for l in lines)
        for d in range(shared,max(0,shared-4),-1):
            lines=query(roots,d=d,budget=nodes*2,n=len(roots))
            if {l.moves[0] for l in lines}==set(roots) and len({l.depth for l in lines})==1:
                break
        else:
            raise RuntimeError("Не завершено сравнение выбранных ходов")
    if not lines or len({l.depth for l in lines})!=1:
        raise RuntimeError("Варианты имеют неодинаковую глубину")
    return sorted(lines,key=lambda l:l.rank,reverse=True)

def evidence(board, line):
    """Only assert geometric facts; tactical payoff is supported by the actual PV."""
    b=board.copy()
    color=b.turn
    first=line.moves[0]
    start_material=material(b,color)
    facts=[]
    castle=b.is_castling(first)
    piece=b.piece_at(first.from_square)
    before_center={s for s in CENTER if b.is_attacked_by(color,s) or b.color_at(s)==color}
    before_pins={s for s in b.piece_map() if b.color_at(s)!=color and b.is_pinned(not color,s)}
    b.push(first)
    if b.is_checkmate():
        facts.append(("mate","Мат: у соперника нет легальной защиты."))
    elif b.is_check():
        facts.append(("check","Шах вынуждает соперника ответить на угрозу королю."))
    if castle:
        facts.append(("castle","Рокировка перемещает короля и ладью."))
    gained={s for s in CENTER if b.is_attacked_by(color,s) or b.color_at(s)==color}-before_center
    if gained:
        facts.append(("center","Добавлен контроль центра: "+", ".join(chess.square_name(s) for s in sorted(gained))+"."))
    if piece.piece_type in (chess.KNIGHT,chess.BISHOP) and chess.square_rank(first.from_square)==(0 if color else 7) and chess.square_rank(first.to_square)!=(0 if color else 7):
        facts.append(("development","Лёгкая фигура выведена с первой линии."))
    pins=[s for s in b.piece_map() if b.color_at(s)!=color and b.is_pinned(not color,s) and s not in before_pins]
    if pins:
        facts.append(("pin","Абсолютная связка: "+", ".join(chess.square_name(s) for s in pins)+" не может уйти с линии защиты короля."))
    targets={s for s in b.attacks(first.to_square) if b.color_at(s)==(not color) and b.piece_type_at(s) in (2,3,4,5,6)}
    if b.is_pinned(color,first.to_square):
        targets &= set(b.pin(color,first.to_square))
    if len(targets)>=2:
        facts.append(("double_attack","Двойное нападение на "+", ".join(chess.square_name(s) for s in sorted(targets))+"."))
    if board.is_capture(first):
        facts.append(("capture","Взятие на "+chess.square_name(first.to_square)+"."))
    # Track immediate reply and concrete consequences in engine PV, not hypothetical intent.
    if len(line.moves)>1:
        reply=line.moves[1]
        reply_name=b.san(reply)
        captured=b.is_capture(reply)
        is_recapture=captured and reply.to_square==first.to_square
        b.push(reply)
        delta=material(b,color)-start_material
        if captured and delta<=-250:
            facts.append(("material_loss",f"В рассчитанном варианте ответ {reply_name} приводит к материальному минусу {abs(delta)/100:.1f} пешки относительно исходной позиции."))
        if is_recapture and delta<=-250 and (line.mate is not None and line.mate>0 or line.cp is not None and line.cp>=-30):
            facts.append(("sacrifice","Вариант допускает потерю материала, но оценка движка указывает на компенсацию."))
        if len(line.moves)>2 and len(targets)>=2:
            follow=line.moves[2]
            if follow.from_square==first.to_square and follow.to_square in targets and b.is_capture(follow):
                facts.append(("fork_payoff","В варианте двойное нападение реализуется взятием "+b.san(follow)+"."))
    return facts

def fmt(line):
    return ("мат "+str(line.mate)) if line.mate is not None else f"{line.cp/100:+.2f}"

def classify(best, actual, alternatives, facts):
    if best.mate is not None or actual.mate is not None:
        if actual.mate is not None and actual.mate<0 and (best.mate is None or best.mate>0):
            return "Зевок",None
        if best.mate is not None and best.mate>0 and actual.mate is None:
            return "Упущенная возможность",None
        if best.mate is None and actual.mate is not None and actual.mate<0:
            return "Зевок",None
        if actual.rank==best.rank:
            return "Лучший",None
        return "Хороший",None
    loss=max(0,best.cp-actual.cp)
    if loss<=15 and any(k=="sacrifice" for k,_ in facts) and len(alternatives)>1 and best.rank-alternatives[1].rank>=80:
        return "Блестящий",loss
    if loss<=15 and len(alternatives)>1 and best.rank-alternatives[1].rank>=100:
        return "Великолепный",loss
    if loss>=120 and best.cp>=150 and actual.cp<=0:
        return "Упущенная возможность",loss
    if loss==0: return "Лучший",loss
    if loss<=25: return "Отличный",loss
    if loss<=60: return "Хороший",loss
    if loss<=120: return "Неточность",loss
    if loss<=220: return "Ошибка",loss
    return "Зевок",loss

@lru_cache(maxsize=1)
def opening_book():
    book={}
    with (Path(__file__).parent/"openings.pgn").open(encoding="utf-8") as file:
        while game:=chess.pgn.read_game(file):
            b=game.board()
            for m in game.mainline_moves():
                book.setdefault(" ".join(b.fen().split()[:4]),set()).add(m.uci())
                b.push(m)
    return book

def review_move(board, move, analyst, level="Новичок"):
    if move not in board.legal_moves:
        raise ValueError("Illegal move")
    lines=analyst.lines(board,played=move)
    best=lines[0]
    actual=next(l for l in lines if l.moves[0]==move)
    facts=evidence(board,actual)
    grade,loss=classify(best,actual,lines,facts)
    if grade in ("Лучший","Отличный","Хороший") and loss is not None and loss<=60 and move.uci() in opening_book().get(" ".join(board.fen().split()[:4]),set()):
        grade="Книжный"
        facts.append(("book","Ход присутствует в небольшом дебютном каталоге FrishFish."))
    if board.legal_moves.count()==1:
        grade="Вынужденный"
        facts.append(("forced","Это единственный легальный ход."))
    if any(k=="mate" for k,_ in facts):
        grade="Мат"
    best_facts=evidence(board,best)
    reason=[f"{board.san(move)}: оценка {fmt(actual)}; лучший вариант {board.san(best.moves[0])} ({fmt(best)})."]
    if loss is not None and loss>60:
        reason.append(f"Потеря оценки: {loss/100:.2f} пешки.")
    if loss is None and best.mate!=actual.mate:
        reason.append("Матовые оценки не переводятся в сантипешки.")
    reason.extend(t for _,t in facts[:(2 if level=="Новичок" else 6)])
    if best.moves[0]!=move:
        reason.append("Вместо этого: "+board.variation_san(best.moves[:(3 if level=="Новичок" else 6)])+".")
        if best_facts:
            reason.append(best_facts[0][1])
    reason.append("Расчёт сыгранного хода: "+board.variation_san(actual.moves[:(3 if level=="Новичок" else 6)])+".")
    if level=="Продвинутый":
        reason.append(f"Глубина {actual.depth}; кандидаты: "+ "; ".join(board.san(l.moves[0])+" "+fmt(l) for l in lines[:3])+".")
    return dict(ply=board.ply()+1,san=board.san(move),grade=grade,loss=loss,comment=" ".join(reason),
                best=board.san(best.moves[0]),actual=actual.json(board),alternatives=[l.json(board) for l in lines[:3]],
                motifs=[dict(kind=k,text=t) for k,t in facts],engine=analyst.name,
                white_cp=actual.cp*(1 if board.turn else -1) if actual.cp is not None else None)

def review_game(board, analyst, level, progress=lambda a,b:None, cancelled=lambda:False):
    b=board.root()
    moves=list(board.move_stack)
    results=[]
    for i,m in enumerate(moves):
        if cancelled(): break
        results.append(review_move(b,m,analyst,level))
        b.push(m)
        progress(i+1,len(moves))
    return results
