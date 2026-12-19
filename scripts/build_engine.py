"""Build the exact upstream C++ FrishFish source, not a substitute engine."""
import os
from pathlib import Path
import subprocess
import sys
import shutil
ROOT=Path(__file__).resolve().parents[1]
PIN="4bed73335a395ebeb8fe87e24b466e5b901a3d04"
src=ROOT/"engine"/"Chess"
if not src.exists():
    src.parent.mkdir(exist_ok=True)
    subprocess.run(["git","clone","https://github.com/Frish07/Chess.git",str(src)],check=True)
subprocess.run(["git","checkout","--detach",PIN],cwd=src,check=True)
if subprocess.check_output(["git","rev-parse","HEAD"],cwd=src,text=True).strip()!=PIN:
    raise RuntimeError("Unexpected FrishFish revision")
subprocess.run([sys.executable,"frishfish/build.py","enhanced",*sys.argv[1:]],cwd=src,check=True)
suffix=".exe" if os.name=="nt" else ""
binary=src/"frishfish"/".build"/("enhanced"+suffix)
print("Engine:",binary)
