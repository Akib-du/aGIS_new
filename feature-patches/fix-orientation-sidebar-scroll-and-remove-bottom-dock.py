#!/usr/bin/env python3
"""Remove the nonfunctional bottom dock, make the Contents sidebar scroll, and
allow normal Android Activity recreation so MapView is rebuilt on rotation."""

from pathlib import Path

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
MANIFEST = Path("agis14/app/src/main/AndroidManifest.xml")

source = MAIN.read_text(encoding="utf-8")
manifest = MANIFEST.read_text(encoding="utf-8")

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    return text.replace(old, new, 1)

# A fixed orientation plus configChanges prevents Android from recreating the
# Activity. That keeps the old MapView/GL surface alive through a size change.
# Allow both orientations and let Activity recreation rebuild MapView; the
# preceding retained-state patch transfers vector/raster models and camera.
manifest = manifest.replace(' android:screenOrientation="landscape"', "")
manifest = manifest.replace(' android:configChanges="orientation|screenSize|keyboardHidden"', "")
activity_line = next((line for line in manifest.splitlines() if 'android:name=".MainActivity"' in line), "")
if not activity_line:
    raise SystemExit("MainActivity manifest declaration not found")
if "android:screenOrientation" in activity_line or "android:configChanges" in activity_line:
    raise SystemExit("MainActivity must use normal orientation recreation")
if 'android:name=".MainActivity"' not in activity_line:
    raise SystemExit("MainActivity manifest validation failed")

# Keep the Contents heading and Add Data/Folder actions fixed. Make the layer
# list and Catalog one vertical scroll surface so neither is squeezed off-screen
# on a phone in landscape orientation.
workspace_anchor = "        workspace = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; setBackgroundColor(uiBg) }\n"
workspace_pos = source.find(workspace_anchor)
if workspace_pos < 0:
    raise SystemExit("Workspace initialization not found")
panel_start = source.find("        leftPanel = LinearLayout(this).apply {", workspace_pos)
panel_end = source.find("        val screenWidthDp =", panel_start)
if panel_start < 0 or panel_end < 0:
    raise SystemExit("Could not isolate the left Contents panel block")

sidebar_block = '''        leftPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(9), dp(7), dp(7), dp(5)); setBackgroundColor(uiPanel)
        }
        leftPanel.addView(panelHeading("Contents"))
        leftPanel.addView(TextView(this).apply {
            text = "Layers"; textSize = 12f; setTextColor(uiMuted); setPadding(dp(2), dp(5), 0, dp(4))
        })
        val quickActions = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        quickActions.addView(smallButton("＋ Data") { openData() })
        quickActions.addView(smallButton("📁 Folder") { openGdbFolder() })
        leftPanel.addView(HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; addView(quickActions) })
        contents = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(0, dp(3), 0, dp(3)) }

        val sidebarScrollContent = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            addView(contents, LinearLayout.LayoutParams(-1, -2))
            addView(panelHeading("Catalog"))
            addView(catalogRow("Data Sources") { openData() })
            addView(catalogRow("Add Data Folder") { openGdbFolder() })
        }
        val leftSidebarScroll = ScrollView(this).apply {
            isFillViewport = true
            isVerticalScrollBarEnabled = true
            isSmoothScrollingEnabled = true
            isScrollbarFadingEnabled = false
            overScrollMode = View.OVER_SCROLL_IF_CONTENT_SCROLLS
            clipToPadding = false
            addView(sidebarScrollContent)
        }
        leftPanel.addView(leftSidebarScroll, LinearLayout.LayoutParams(-1, 0, 1f))
'''
source = source[:panel_start] + sidebar_block + source[panel_end:]

# Remove the bottom dock: its Attribute Table/Console/Log/Results labels were
# placeholder actions. The functional View > Table ribbon command remains.
bottom_start = source.find("        val bottom = LinearLayout(this).apply {")
if bottom_start >= 0:
    status_start = source.find("        status = TextView(this).apply {", bottom_start)
    if status_start < 0:
        raise SystemExit("Status bar boundary after bottom dock not found")
    source = source[:bottom_start] + source[status_start:]
elif "root.addView(bottom)" in source:
    raise SystemExit("Bottom dock addView exists but its declaration could not be located")

if "Triple(\\"▦\\", \\"Table\\") { showTable() }" not in source:
    raise SystemExit("Functional View > Table ribbon command was unexpectedly removed")
required_main = [
    "val sidebarScrollContent = LinearLayout(this).apply",
    "val leftSidebarScroll = ScrollView(this).apply",
    "isVerticalScrollBarEnabled = true",
    'addView(catalogRow("Data Sources") { openData() })',
    'addView(catalogRow("Add Data Folder") { openGdbFolder() })',
    'Triple("▦", "Table") { showTable() }',
    "status = TextView(this).apply",
]
missing = [marker for marker in required_main if marker not in source]
if missing:
    raise SystemExit("Sidebar/dock regression validation failed: " + ", ".join(missing))
if "val bottom = LinearLayout(this).apply" in source or "root.addView(bottom)" in source:
    raise SystemExit("Nonfunctional bottom dock still exists")

MAIN.write_text(source, encoding="utf-8")
MANIFEST.write_text(manifest, encoding="utf-8")
print("Removed bottom dock placeholders; Contents and Catalog now share a vertical scroll surface.")
print("MainActivity orientation now uses normal Activity recreation to rebuild the MapView on rotation.")
