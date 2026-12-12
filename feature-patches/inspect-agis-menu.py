from pathlib import Path
src = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt").read_text(encoding="utf-8")
for title, start_marker, end_marker in [
    ("ANALYSIS MENU", "private fun analysisMenu()", "private fun createLayer"),
    ("RENDER", "private fun render()", "private fun refresh()"),
]:
    start = src.find(start_marker)
    end = src.find(end_marker, start + 1) if start >= 0 else -1
    print("\n===== " + title + " =====")
    print(src[start:end if end > start else start + 10000] if start >= 0 else "NOT FOUND")
