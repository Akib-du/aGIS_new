from pathlib import Path
import re

root = Path("agis14/app/src/main")
terms = re.compile(r"getting\\s*started|Getting Started|Help|WebView|help menu|welcome", re.I)
for path in sorted(root.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in {".kt", ".java", ".xml", ".html"}:
        continue
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        continue
    hits = [i for i, line in enumerate(lines) if terms.search(line)]
    if not hits:
        continue
    print(f"===== {path} ({len(hits)} matches) =====")
    shown = set()
    for i in hits:
        for n in range(max(0, i-5), min(len(lines), i+9)):
            if n not in shown:
                print(f"{n+1}: {lines[n]}")
                shown.add(n)
        print("---")
