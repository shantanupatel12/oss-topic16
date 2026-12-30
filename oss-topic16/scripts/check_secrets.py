import re
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
hits = [str(f.relative_to(root)) for f in root.rglob("*")
        if f.is_file() and not {".venv", ".git"} & set(f.parts)
        and re.search(r"sk-[A-Za-z0-9_\-]{20,}", f.read_text(errors="ignore"))]
print(f"secret scan: {len(hits)} finding(s) {hits or ''}")
sys.exit(1 if hits else 0)
