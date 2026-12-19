"""Preserve upstream package notices inside the portable executable."""
from importlib.metadata import distributions
from pathlib import Path
import shutil
import sys
out=Path(sys.argv[1])
out.mkdir(parents=True,exist_ok=True)
for dist in distributions():
    name=dist.metadata.get("Name","unknown")
    if name.lower().replace("-","_") not in {"chess","pyside6_essentials","shiboken6","pyinstaller","pyinstaller_hooks_contrib"}:
        continue
    for f in dist.files or []:
        if not any(x in str(f).lower() for x in ("license","copying","notice","authors")):
            continue
        src=Path(dist.locate_file(f))
        if src.is_file():
            target=out/name/Path(str(f)).name
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,target)
