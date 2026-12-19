"""Generate a self-contained offline HTML review, without a web server."""
import json
import os
import subprocess
import tempfile
import webbrowser
from pathlib import Path
from collections import Counter

def summary(rows):
    exe=Path(os.environ.get("CHESS_STATS","tools/stats/chess-stats"+(".exe" if os.name=="nt" else "")))
    if exe.is_file():
        try:
            result=subprocess.run([str(exe.resolve())],input=json.dumps(rows),text=True,capture_output=True,check=True,timeout=5)
            return json.loads(result.stdout)
        except (OSError,ValueError,subprocess.SubprocessError):
            pass
    return {"white":side_stats(rows,1),"black":side_stats(rows,0)}

def side_stats(rows, parity):
    subset=[r for r in rows if r["ply"]%2==parity]
    losses=[r["loss"] for r in subset if r.get("loss") is not None]
    return {"moves":len(subset),"mean_loss":sum(losses)/len(losses) if losses else None,
            "grades":dict(Counter(r["grade"] for r in subset))}

def generate_report(board, rows, directory):
    base=Path(__file__).parent/"web"
    html=(base/"review.html").read_text(encoding="utf-8")
    js=(base/"review.js").read_text(encoding="utf-8")
    positions=[]; b=board.root()
    for m in [None]+list(board.move_stack):
        if m is not None:b.push(m)
        positions.append(b.board_fen())
    payload=json.dumps({"rows":rows,"root_ply":board.root().ply(),"positions":positions,"summary":summary(rows)},ensure_ascii=False).replace("<","\\u003c")
    html=html.replace("<!--DATA-->",'<script type="application/json" id="data">'+payload+'</script>')
    html=html.replace("<!--SCRIPT-->",'<script>'+js+'</script>')
    target=Path(directory)/"review.html";target.write_text(html,encoding="utf-8");return target

def open_report(board, rows):
    path=generate_report(board,rows,tempfile.mkdtemp(prefix="chess-review-"))
    webbrowser.open(path.as_uri())
