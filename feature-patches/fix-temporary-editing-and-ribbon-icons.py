from pathlib import Path
import shutil

glyph_source = Path("feature-patches/RibbonGlyphDrawable.kt")
glyph_target = Path("agis14/app/src/main/java/com/agis/app/RibbonGlyphDrawable.kt")
if not glyph_source.is_file():
    raise SystemExit("Ribbon glyph drawable source is missing")
glyph_target.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(glyph_source, glyph_target)

main_path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
main = main_path.read_text(encoding="utf-8")

def replace_once(old: str, new: str, label: str) -> None:
    global main
    count = main.count(old)
    if count == 0 and new in main:
        return
    if count == 0 and label == "edit session ribbon actions":
        show_start = main.find("private fun showRibbonTab(tab: String)")
        edit_start = main.find('            "Edit" -> {', show_start)
        action_start = main.find("                if (editSessionActive) {", edit_start)
        action_end = main.find("                ribbonPanel.addView(actions)", action_start)
        if min(show_start, edit_start, action_start, action_end) < 0:
            raise SystemExit("edit session ribbon action block not found after preceding patches")
        main = main[:action_start] + new + "\n" + main[action_end:]
        return
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    main = main.replace(old, new, 1)

replace_once('''                if (editSessionActive) {
                    actions.addView(smallButton("Cancel Editing") { confirmCancelEditing() })
                    actions.addView(smallButton("Save and Stop Editing") { saveAndStopEditing() })
                } else actions.addView(smallButton("Start Editing") { beginEditingSession() })''', '''                if (editSessionActive) {
                    actions.addView(smallButton("Save Edits") { saveEditsCheckpoint() })
                    actions.addView(smallButton("Discard Edits") { confirmCancelEditing() })
                    actions.addView(smallButton("Stop Editing") { saveAndStopEditing() })
                } else actions.addView(smallButton("Start Editing") { beginEditingSession() })''', "edit session ribbon actions")
replace_once('''layers.add(GisLayer(name = name.text.toString().ifBlank { "New_Features" }, geometryType = geometryType))''', '''layers.add(GisLayer(name = name.text.toString().ifBlank { "New_Features" }, geometryType = geometryType, sourceFormat = "Temporary"))''', "Create Feature Class temporary source")
replace_once('''layers.add(GisLayer(name = name.text.toString().trim().ifBlank { "New_Features" }, geometryType = type))''', '''layers.add(GisLayer(name = name.text.toString().trim().ifBlank { "New_Features" }, geometryType = type, sourceFormat = "Temporary"))''', "Create Features temporary source")
replace_once('''                status.text = "Edits saved to project • ${displayName(uri)}"
                if (pendingStopEditingAfterSave) {''', '''                status.text = "Edits saved to project • ${displayName(uri)}"
                if (editSessionActive) editSessionSnapshot = projectSnapshot()
                if (pendingStopEditingAfterSave) {''', "project save checkpoint")
replace_once('''    private fun saveAndStopEditing() {
''', '''    private fun saveEditsCheckpoint() {
        if (!editSessionActive) { message("Start an edit session first."); return }
        if (sketch.isNotEmpty() && !finishSketch()) {
            status.text = "Finish or cancel the current sketch before saving edits."
            return
        }
        pendingStopEditingAfterSave = false
        saveProject()
        if (currentProjectUri == null) status.text = "Choose a location to save the edited aGIS project."
    }

    private fun saveAndStopEditing() {
''', "Save Edits checkpoint method")
replace_once('''        if (writable.isEmpty()) {
            message("No source Shapefile or File Geodatabase is linked to the current layers. Use Export to create a dataset for new or unsupported layers.")
            return
        }''', '''        if (writable.isEmpty()) {
            val temporaryCount = layers.count { it.sourceFormat.isBlank() || it.sourceFormat == "Temporary" }
            if (temporaryCount > 0) {
                AlertDialog.Builder(this).setTitle("Stop Editing")
                    .setMessage("$temporaryCount temporary layer(s) contain your edits. Save the complete aGIS project before stopping, or export a layer from Edit > Attributes > Export Features.")
                    .setNegativeButton("Keep Editing", null)
                    .setNeutralButton("Save Project") { _, _ -> pendingStopEditingAfterSave = true; saveProject() }
                    .setPositiveButton("Stop Without Saving") { _, _ -> stopEditing() }.show()
                return
            }
            message("No writable Shapefile or File Geodatabase source is linked to the current layers.")
            return
        }''', "temporary layer stop-editing path")
replace_once('''                    currentProjectUri = uri
                    status.text = "Edits saved to project • ${displayName(uri)}"
                    if (pendingStopEditingAfterSave) {''', '''                    currentProjectUri = uri
                    status.text = "Edits saved to project • ${displayName(uri)}"
                    if (editSessionActive) editSessionSnapshot = projectSnapshot()
                    if (pendingStopEditingAfterSave) {''', "Save As checkpoint")

old_ribbon = '''    private fun ribbonTool(symbol: String, label: String, action: () -> Unit) {
        val item = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER; setPadding(dp(7), dp(3), dp(7), dp(2))
            background = rounded(0x00202d3a, dp(4)); setOnClickListener { action() }
            layoutParams = LinearLayout.LayoutParams(-2, dp(69)).apply { setMargins(dp(2), 0, dp(2), 0) }
        }
        item.addView(TextView(this).apply {
            text = symbol; textSize = 23f; gravity = Gravity.CENTER
            setTextColor(if (symbol in listOf("＋", "✚", "⬡")) 0xff62c58a.toInt() else 0xffd8e5ef.toInt())
        }, LinearLayout.LayoutParams(-1, dp(38)))
        item.addView(TextView(this).apply { text = label; textSize = 10f; gravity = Gravity.CENTER; setTextColor(uiText); maxLines = 1 })
        ribbonPanel.addView(item)
    }
'''
new_ribbon = '''    private fun ribbonTool(symbol: String, label: String, action: () -> Unit) {
        val iconRes = when (label) {
            "Zoom In" -> R.drawable.zoom_in_16
            "Zoom Out" -> R.drawable.zoom_out_16
            "Pan" -> R.drawable.pan_16
            "Full Extent" -> R.drawable.full_extent_16
            "Add Data", "Open" -> R.drawable.add_data_16
            "Identify" -> R.drawable.identify_16
            "Measure" -> R.drawable.measure_16
            "Select" -> R.drawable.select_16
            "Clear Selection" -> R.drawable.clear_selection_16
            "Buffer" -> R.drawable.buffer_16
            "Clip" -> R.drawable.clip_16
            "Merge" -> R.drawable.merge_16
            "Attribute Table", "Table" -> R.drawable.attribute_table_16
            "Layers", "Contents" -> R.drawable.layers_16
            "Export Map" -> R.drawable.export_map_16
            "Georeference" -> R.drawable.georeference_16
            "Edit Vertices" -> R.drawable.edit_vertices_16
            "Save", "Save Edits" -> R.drawable.save_16
            "Print" -> R.drawable.print_16
            "Settings" -> R.drawable.settings_16
            "Search" -> R.drawable.search_16
            "Bookmark" -> R.drawable.bookmark_16
            "Go To XY" -> R.drawable.go_to_xy_16
            "Symbology" -> R.drawable.symbology_16
            else -> 0
        }
        val item = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(dp(2), dp(2), dp(2), dp(1))
            background = rounded(0x00000000, dp(3))
            isClickable = true
            isFocusable = true
            contentDescription = label
            tooltipText = label
            setOnClickListener { action() }
            layoutParams = LinearLayout.LayoutParams(dp(56), dp(54)).apply { setMargins(dp(1), dp(1), dp(1), dp(1)) }
        }
        if (iconRes != 0) {
            item.addView(ImageView(this).apply {
                setImageResource(iconRes)
                scaleType = ImageView.ScaleType.FIT_CENTER
                contentDescription = label
            }, LinearLayout.LayoutParams(dp(22), dp(22)))
        } else {
            item.addView(TextView(this).apply {
                text = symbol; textSize = 16f; gravity = Gravity.CENTER; setTextColor(uiText)
            }, LinearLayout.LayoutParams(dp(22), dp(22)))
        }
        item.addView(TextView(this).apply {
            text = label; textSize = 8f; gravity = Gravity.CENTER; setTextColor(uiText); maxLines = 2
        }, LinearLayout.LayoutParams(-1, dp(27)))
        ribbonPanel.addView(item)
    }
'''
replace_once(old_ribbon, new_ribbon, "ArcGIS-inspired ribbon tool tile")
main_path.write_text(main, encoding="utf-8")
print("Temporary editing lifecycle and ribbon UI patch applied.")
