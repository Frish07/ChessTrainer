"""Desktop trainer. All engine work executes off the GUI thread."""
from __future__ import annotations
import sys
import os
import subprocess
from pathlib import Path
import chess
from PySide6.QtCore import Qt, QThread, Signal, QSize
from PySide6.QtGui import QFont, QColor, QPainter, QPen, QBrush, QPainterPath, QPixmap, QIcon
from PySide6.QtWidgets import (QApplication,QComboBox,QGridLayout,QHBoxLayout,QLabel,QListWidget,
    QMainWindow,QMessageBox,QPushButton,QVBoxLayout,QWidget,QSizePolicy,QInputDialog,QProgressBar)
from .core import Analyst,GameStore,commentary
from .review import review_game
from .report import open_report
from .runtime import helper, NO_WINDOW, FROZEN

GLYPHS = dict(zip("PNBRQKpnbrqk","♟♞♝♜♛♚♟♞♝♜♛♚"))
COLORS = {"Блестящий":"#5bd9c5","Великолепный":"#76b6ff","Лучший":"#8ad6aa","Отличный":"#b9d985","Хороший":"#c7c9bc","Неточность":"#f2cd72","Ошибка":"#ef9b62","Зевок":"#f07178","Упущенная возможность":"#e7a1bd","Мат":"#a8e1b4","Книжный":"#ccb284","Вынужденный":"#b3c9df"}

def piece_icon(symbol):
    pix=QPixmap(60,60);pix.fill(Qt.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.Antialiasing)
    f=QFont("Segoe UI Symbol" if os.name=="nt" else "DejaVu Sans");f.setPixelSize(47)
    path=QPainterPath();path.addText(0,0,f,GLYPHS[symbol])
    bounds=path.boundingRect()
    path.translate(30-bounds.center().x(),30-bounds.center().y())
    p.setPen(QPen(QColor("#26383b") if symbol.isupper() else QColor("#0f171b"),1.4))
    p.setBrush(QColor("#fff6e3") if symbol.isupper() else QColor("#26383b"))
    p.drawPath(path);p.end()
    return QIcon(pix)

class Coach(QWidget):
    """Original hand-painted coach avatar."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(110,110)
        self.mood="neutral"
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        def ellipse(x,y,w,h,color):
            p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(x,y,w,h)
        ellipse(4,4,102,102,"#294b53")
        ellipse(14,72,82,42,"#d1a96b")
        ellipse(29,15,53,64,"#48372c")
        ellipse(32,23,48,55,"#e8b993")
        ellipse(25,41,12,16,"#e8b993"); ellipse(75,41,12,16,"#e8b993")
        ellipse(35,21,44,13,"#48372c")
        ellipse(42,43,5,6,"#26333b"); ellipse(65,43,5,6,"#26333b")
        p.setPen(QPen(QColor("#26333b"),2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(36,38,19,15,4,4);p.drawRoundedRect(58,38,19,15,4,4);p.drawLine(55,44,58,44)
        if self.mood=="positive": p.drawArc(46,53,21,13,180*16,180*16)
        elif self.mood=="negative": p.drawArc(46,62,21,9,0,180*16)
        else: p.drawLine(48,64,65,64)
        p.end()

class Task(QThread):
    result=Signal(object)
    failed=Signal(str)
    progress=Signal(int,int)
    def __init__(self,board,move,level,full=False,depth=9,nodes=50000):
        super().__init__()
        self.board=board.copy(stack=True); self.move=move; self.level=level; self.full=full
        self.depth=depth; self.nodes=nodes
    def run(self):
        analyst=None
        try:
            analyst=Analyst(depth=self.depth,nodes=self.nodes)
            if self.full:
                rows=review_game(self.board,analyst,self.level,self.progress.emit,self.isInterruptionRequested)
                if not self.isInterruptionRequested(): self.result.emit(("review",rows))
            else:
                b=self.board.copy(stack=True)
                rows=[]
                if self.move is not None:
                    rows.append((self.move,commentary(b,self.move,analyst,self.level)));b.push(self.move)
                if not b.is_game_over() and not b.turn:
                    m=analyst.candidates(b,1)[0][0]
                    rows.append((m,commentary(b,m,analyst,self.level)))
                self.result.emit(("moves",rows))
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            if analyst:
                try: analyst.close()
                except Exception: pass

class Window(QMainWindow):
    def __init__(self,store=None):
        super().__init__()
        self.setWindowTitle("Chess Trainer — FrishFish Studio")
        self.resize(1170,790)
        self.board=chess.Board(); self.store=store or GameStore(); self.reviews=[]
        self.selected=None; self.view_ply=None; self.archived=False; self.saved_id=None; self.worker=None
        self.icons={symbol:piece_icon(symbol) for symbol in GLYPHS}
        self.make_ui(); self.refresh()

    def make_ui(self):
        root=QWidget(); self.setCentralWidget(root)
        layout=QHBoxLayout(root);layout.setContentsMargins(22,20,22,20);layout.setSpacing(22)
        left=QVBoxLayout(); title=QLabel("CHESS  /  TRAINER");title.setObjectName("title");left.addWidget(title)
        self.status=QLabel();left.addWidget(self.status)
        grid=QGridLayout();grid.setSpacing(0)
        self.squares={}
        for rank in range(7,-1,-1):
            for file in range(8):
                sq=chess.square(file,rank);btn=QPushButton()
                btn.setMinimumSize(56,56);btn.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
                btn.setFont(QFont("Segoe UI Symbol",32));btn.setAccessibleName(chess.square_name(sq))
                btn.clicked.connect(lambda _,s=sq:self.click_square(s))
                grid.addWidget(btn,7-rank,file);self.squares[sq]=btn
        left.addLayout(grid,1)
        controls=QHBoxLayout()
        for name,fn in [("Новая партия",self.new_game),("◀",lambda:self.navigate(-1)),("▶",lambda:self.navigate(1)),("Сохранить",self.save_game)]:
            btn=QPushButton(name);btn.clicked.connect(fn);controls.addWidget(btn)
        left.addLayout(controls);layout.addLayout(left,3)
        right=QVBoxLayout()
        head=QHBoxLayout();self.avatar=Coach();head.addWidget(self.avatar)
        meta=QVBoxLayout();name=QLabel("Алекс · тренер");name.setObjectName("title");meta.addWidget(name)
        meta.addWidget(QLabel("Локальный анализ FrishFish"))
        self.level=QComboBox();self.level.addItems(["Новичок","Любитель","Продвинутый"]);meta.addWidget(self.level)
        head.addLayout(meta,1);right.addLayout(head)
        self.coach=QLabel("Выбери фигуру и сделай первый ход.");self.coach.setObjectName("coach")
        self.coach.setWordWrap(True);self.coach.setTextInteractionFlags(Qt.TextSelectableByMouse);right.addWidget(self.coach)
        self.progress=QProgressBar();self.progress.hide();right.addWidget(self.progress)
        controls=QHBoxLayout()
        for name,fn in [("Game Review",self.full_review),("Отчёт",self.report),("Озвучить",self.speak)]:
            btn=QPushButton(name);btn.clicked.connect(fn);controls.addWidget(btn)
        right.addLayout(controls)
        right.addWidget(QLabel("ХОДЫ И ОЦЕНКИ"))
        self.moves=QListWidget();self.moves.itemClicked.connect(lambda item:self.show_ply(self.moves.row(item)+1) if not self.worker else None);right.addWidget(self.moves,2)
        right.addWidget(QLabel("АРХИВ ПАРТИЙ"));self.history=QListWidget();right.addWidget(self.history,1)
        btns=QHBoxLayout()
        for name,fn in [("Открыть",self.open_archive),("Удалить",self.delete_archive)]:
            btn=QPushButton(name);btn.clicked.connect(fn);btns.addWidget(btn)
        right.addLayout(btns);layout.addLayout(right,2);self.reload_archive()
        self.setStyleSheet("""
        QWidget {background:#16232b;color:#e8eee9;font-size:14px}
        QLabel#title {font-size:23px;font-weight:700;color:#e6c189}
        QLabel#coach {background:#22363e;border:1px solid #3a535b;padding:14px;border-radius:12px;min-height:110px}
        QPushButton {background:#2e464e;border:1px solid #42606a;border-radius:6px;padding:9px}
        QPushButton:hover {background:#41636a}
        QListWidget,QComboBox {background:#20323a;border:1px solid #39525a;border-radius:6px;padding:5px}
        QProgressBar {border:1px solid #39525a;text-align:center} QProgressBar::chunk{background:#5cae98}
        """)

    def shown_board(self):
        if self.view_ply is None:return self.board
        b=self.board.root()
        for m in self.board.move_stack[:self.view_ply]:b.push(m)
        return b

    def refresh(self):
        b=self.shown_board()
        legal={m.to_square for m in self.board.legal_moves if m.from_square==self.selected} if self.selected is not None else set()
        last=b.peek() if b.move_stack else None
        for sq,btn in self.squares.items():
            piece=b.piece_at(sq)
            btn.setIcon(self.icons[piece.symbol()] if piece else QIcon());btn.setIconSize(QSize(57,57))
            btn.setText("·" if not piece and sq in legal else "")
            color="#e5ddc8" if (chess.square_rank(sq)+chess.square_file(sq))%2 else "#64877d"
            if last and sq in (last.from_square,last.to_square):color="#aaae67"
            if sq==self.selected:color="#efbf63"
            elif sq in legal:color="#91c5a0"
            if b.is_check() and sq==b.king(b.turn):color="#da777c"
            fg="#202b30" if not piece or not piece.color else "#fff9e6"
            btn.setStyleSheet(f"QPushButton{{background:{color};color:{fg};border:0;border-radius:0;padding:0;font-size:45px;font-family: 'DejaVu Sans', 'Segoe UI Symbol'}}")
        self.moves.clear();p=self.board.root()
        for i,m in enumerate(self.board.move_stack):
            r=next((x for x in self.reviews if x["ply"]==p.ply()+1),{})
            self.moves.addItem(f"{p.fullmove_number}{'.' if p.turn else '...'} {p.san(m):9} {r.get('grade','')}")
            self.moves.item(i).setForeground(QColor(COLORS.get(r.get("grade"),"#e8eee9")));p.push(m)
        if self.view_ply:self.moves.setCurrentRow(self.view_ply-1)
        self.status.setText(f"{'Белые' if b.turn else 'Чёрные'} на ходу  ·  {self.board.result()}"+("  ·  просмотр" if self.view_ply is not None else ""))

    def click_square(self,sq):
        if self.worker or self.archived or self.view_ply is not None or not self.board.turn or self.board.is_game_over():return
        options=[m for m in self.board.legal_moves if m.from_square==self.selected and m.to_square==sq]
        if options:
            move=options[0]
            if len(options)>1:
                names={"Ферзь":chess.QUEEN,"Ладья":chess.ROOK,"Слон":chess.BISHOP,"Конь":chess.KNIGHT}
                name,ok=QInputDialog.getItem(self,"Превращение","Выбери фигуру",list(names),0,False)
                if not ok:return
                move=next(m for m in options if m.promotion==names[name])
            self.selected=None;self.start_task(move)
        else:self.selected=sq if self.board.color_at(sq)==chess.WHITE else None
        self.refresh()

    def start_task(self,move=None,full=False):
        if self.worker:return
        self.progress.show();self.progress.setRange(0,0)
        self.coach.setText("Разбираю варианты…")
        self.worker=Task(self.board,move,self.level.currentText(),full,12 if full else 8,150000 if full else 50000)
        self.worker.result.connect(self.task_result);self.worker.failed.connect(self.error)
        self.worker.progress.connect(self.set_progress);self.worker.finished.connect(self.done)
        self.worker.start()

    def set_progress(self,i,n):
        self.progress.setRange(0,n);self.progress.setValue(i)

    def task_result(self,data):
        kind,rows=data
        if kind=="review":
            self.reviews=rows
            if self.saved_id is not None:self.store.save(self.board,self.reviews,game_id=self.saved_id)
            self.show_ply(1)
        else:
            for move,r in rows:self.board.push(move);self.reviews.append(r)
            # Prioritize the player's explanation over the opponent's response.
            if rows:self.display_review(rows[0][1])
            if self.board.is_game_over():self.save_game()
        self.refresh()

    def error(self,msg):self.coach.setText("Анализ не завершён: "+msg)
    def done(self):
        w=self.worker;self.worker=None;self.progress.hide()
        if w:w.deleteLater()
        self.refresh()

    def display_review(self,r):
        self.coach.setText(r["grade"]+" · "+r["san"]+"\n\n"+r["comment"])
        self.avatar.mood="positive" if r["grade"] in ("Блестящий","Великолепный","Лучший","Отличный","Мат") else "negative" if r["grade"] in ("Ошибка","Зевок") else "neutral"
        self.avatar.update()

    def show_ply(self,ply):
        self.view_ply=max(0,min(ply,len(self.board.move_stack)))
        self.selected=None
        b=self.shown_board()
        r=next((r for r in self.reviews if r["ply"]==b.ply()),None)
        if r and self.view_ply:self.display_review(r)
        else:self.coach.setText("Начальная позиция." if not self.view_ply else "Для этого хода пока нет анализа.")
        self.refresh()

    def navigate(self,d):
        if self.worker:return
        cur=len(self.board.move_stack) if self.view_ply is None else self.view_ply
        if d>0 and cur+d>=len(self.board.move_stack) and not self.archived:
            self.show_ply(len(self.board.move_stack));self.view_ply=None;self.refresh()
        else:self.show_ply(cur+d)

    def full_review(self):
        if not self.worker and self.board.move_stack:self.start_task(full=True)

    def new_game(self):
        if self.worker:return
        self.board=chess.Board();self.reviews=[];self.view_ply=None;self.archived=False;self.saved_id=None;self.selected=None
        self.coach.setText("Новая партия. Ты играешь белыми.");self.refresh()

    def save_game(self):
        if not self.board.move_stack:return
        self.saved_id=self.store.save(self.board,self.reviews,game_id=self.saved_id);self.reload_archive()

    def reload_archive(self):
        self.history.clear()
        for gid,created,w,b,result in self.store.list_games():
            self.history.addItem(f"#{gid}  ·  {created[:10]}  ·  {result}")
            self.history.item(self.history.count()-1).setData(Qt.UserRole,gid)

    def archive_id(self):
        item=self.history.currentItem();return item.data(Qt.UserRole) if item else None

    def open_archive(self):
        gid=self.archive_id()
        if self.worker or gid is None:return
        game,_=self.store.load(gid);self.board=game.end().board();self.reviews=self.store.load_details(gid)
        self.archived=True;self.saved_id=gid;self.show_ply(0)

    def delete_archive(self):
        gid=self.archive_id()
        if self.worker or gid is None:return
        if QMessageBox.question(self,"Удаление",f"Удалить партию #{gid}?")==QMessageBox.Yes:
            self.store.delete(gid)
            if self.saved_id==gid:self.saved_id=None
            self.reload_archive()

    def report(self):
        if self.reviews:open_report(self.board,self.reviews)

    def speak(self):
        exe=helper("speech")
        if not exe or not exe.is_file():
            msg="Модуль озвучки отсутствует. Скачай полную portable-сборку." if FROZEN else "Собери Windows Speech: dotnet build tools/Speech -c Release"
            QMessageBox.information(self,"Озвучка",msg);return
        try:
            subprocess.Popen([str(exe),self.coach.text()], cwd=exe.parent, creationflags=NO_WINDOW)
        except OSError as error:
            QMessageBox.warning(self,"Озвучка",str(error))

    def closeEvent(self,event):
        if self.worker:
            self.worker.requestInterruption();self.worker.wait()
        self.store.db.close();super().closeEvent(event)

def main():
    app=QApplication(sys.argv);app.setStyle("Fusion");window=Window();window.show();sys.exit(app.exec())
