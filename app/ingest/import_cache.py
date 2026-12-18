"""python -m app.ingest.import_cache <old cache folder>
Copies model transcriptions (vision and audio) from an earlier run's cache into index/media, so the next run
re-reads no scan and costs no quota. Embedding entries are skipped: the 384-dim vectors are rebuilt locally."""
import json, shutil, sys
from pathlib import Path
from . import config as C

src = Path(sys.argv[1])
n = 0
for f in src.glob("*.json"):
    try:
        if "text" in json.loads(f.read_text(encoding="utf-8")):
            shutil.copy2(f, C.CACHE / f.name); n += 1
    except (ValueError, UnicodeDecodeError):
        continue
print(f"copied {n} transcriptions into {C.CACHE}")
