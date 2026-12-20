from pathlib import Path
import re

root = Path("agis14/app/src/main")
patterns = re.compile(
    r"Contents|contents|legend|color.?ramp|colorRamp|symbology|opacity|alpha|export.*selected|selected.*export|selectedFeatures|selection",
    re.I
)
print("===== RASTER LEGEND / SYMBOLOGY / VECTOR OPACITY / SELECTED EXPORT INSPECTION =====")
for path in sorted(root.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in {".kt", ".java", ".py", ".xml"}:
        continue
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except Exception:
        continue
    hits = [i for i, line in enumerate(lines) if patterns.search(line)]
    if not hits:
        continue
    print(f"### {path} ({len(hits)} matches)")
    ranges = []
    for i in hits:
        a, b = max(0, i-5), min(len(lines), i+9)
        if ranges and a <= ranges[-1][1] + 2:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], b))
        else:
            ranges.append((a,b))
    for a,b in ranges:
        print(f"--- lines {a+1}-{b} ---")
        for n in range(a,b):
            print(f"{n+1}: {lines[n]}")
