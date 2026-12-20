from pathlib import Path
import re

roots = [
    Path("agis14/app/src/main/java"),
    Path("agis14/app/src/main/python"),
]
patterns = re.compile(
    r"color.?ramp|colour.?ramp|renderer|symbology|opacity|alpha|contents|layer.?list|raster|stretch|unique.?value|class.?break",
    re.I,
)
for root in roots:
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".kt", ".java", ".py"}:
            continue
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except Exception:
            continue
        hits = [i for i, line in enumerate(lines) if patterns.search(line)]
        if not hits:
            continue
        print(f"===== {path} ({len(hits)} matching lines) =====")
        ranges = []
        for i in hits:
            a, b = max(0, i-4), min(len(lines), i+7)
            if ranges and a <= ranges[-1][1] + 1:
                ranges[-1] = (ranges[-1][0], max(ranges[-1][1], b))
            else:
                ranges.append((a, b))
        for a, b in ranges:
            for n in range(a, b):
                print(f"{n+1}: {lines[n]}")
            print("---")
