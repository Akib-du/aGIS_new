from pathlib import Path
import re

p = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
lines = p.read_text(encoding="utf-8").splitlines()
pat = re.compile(r"(?i)\b(aoi|area.?of.?interest|map.?extent|extent.?aoi|draw.?polygon|imagery|sentinel|landsat|download.?image)\b")
hits = [i for i, line in enumerate(lines) if pat.search(line)]
print("===== AOI / imagery source inspection =====")
print(f"Matched {len(hits)} source lines in {p}")
ranges = []
for i in hits:
    a, b = max(0, i-10), min(len(lines), i+13)
    if ranges and a <= ranges[-1][1] + 2:
        ranges[-1] = (ranges[-1][0], max(ranges[-1][1], b))
    else:
        ranges.append((a,b))
for a,b in ranges:
    print(f"--- MainActivity.kt:{a+1}-{b} ---")
    for n in range(a,b):
        print(f"{n+1}: {lines[n]}")
