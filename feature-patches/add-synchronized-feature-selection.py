from pathlib import Path

p = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
s = p.read_text(encoding="utf-8")

old_block = """        fun cell(text: String, header: Boolean): TextView = TextView(this).apply {
            this.text = text; textSize = if (header) 11f else 12f
            setTextColor(if (header) 0xff263b50.toInt() else 0xff34495e.toInt())
            setTypeface(null, if (header) android.graphics.Typeface.BOLD else android.graphics.Typeface.NORMAL)
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(9), dp(10), dp(9))
            minWidth = dp(112)
            setBackgroundColor(if (header) 0xffe8eef4.toInt() else 0xffffffff.toInt())
        }
        val headerRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fields.forEach { headerRow.addView(cell(it, true)) }
        table.addView(headerRow)
        layer.features.forEachIndexed { rowIndex, feature ->
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; isClickable = true }
            fields.forEach { field -> row.addView(cell(feature.attributes[field] ?: "", false)) }
            row.setBackgroundColor(if (rowIndex % 2 == 0) 0xffffffff.toInt() else 0xfff3f6f9.toInt())
            row.setOnClickListener {
                selectedLayer = active; selectedFeature = rowIndex
                editFeature(active, rowIndex)
            }
            table.addView(row)
        }
"""
new_block = """        fun cell(text: String, header: Boolean, selected: Boolean = false): TextView = TextView(this).apply {
            this.text = text; textSize = if (header) 11f else 12f
            setTextColor(if (header) 0xff263b50.toInt() else 0xff263b50.toInt())
            setTypeface(null, if (header) android.graphics.Typeface.BOLD else android.graphics.Typeface.NORMAL)
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(10), dp(9), dp(10), dp(9))
            minWidth = dp(112)
            setBackgroundColor(when {
                header -> 0xffe8eef4.toInt()
                selected -> 0xffffdf9e.toInt()
                else -> 0xffffffff.toInt()
            })
        }
        val headerRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL }
        fields.forEach { headerRow.addView(cell(it, true)) }
        table.addView(headerRow)
        val tableRows = mutableListOf<Pair<LinearLayout, List<TextView>>>()
        layer.features.forEachIndexed { rowIndex, feature ->
            val initiallySelected = selectedLayer == active && selectedFeature == rowIndex
            val rowCells = mutableListOf<TextView>()
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; isClickable = true; isFocusable = true }
            fields.forEach { field ->
                val valueCell = cell(feature.attributes[field] ?: "", false, initiallySelected)
                rowCells.add(valueCell)
                row.addView(valueCell)
            }
            row.setBackgroundColor(if (initiallySelected) 0xffffdf9e.toInt() else if (rowIndex % 2 == 0) 0xffffffff.toInt() else 0xfff3f6f9.toInt())
            row.setOnClickListener {
                active = active.coerceIn(0, layers.lastIndex)
                selectedLayer = active
                selectedFeature = rowIndex
                render()
                tableRows.forEachIndexed { index, entry ->
                    val selected = index == selectedFeature && selectedLayer == active
                    val base = if (index % 2 == 0) 0xffffffff.toInt() else 0xfff3f6f9.toInt()
                    entry.first.setBackgroundColor(if (selected) 0xffffdf9e.toInt() else base)
                    entry.second.forEach { it.setBackgroundColor(if (selected) 0xffffdf9e.toInt() else base) }
                }
                status.text = "Selected " + layer.name + " • feature " + (rowIndex + 1)
            }
            row.setOnLongClickListener {
                selectedLayer = active; selectedFeature = rowIndex
                render()
                editFeature(active, rowIndex)
                true
            }
            tableRows.add(row to rowCells)
            table.addView(row)
        }
"""
if old_block not in s:
  if "val tableRows = mutableListOf<Pair<LinearLayout, List<TextView>>>()" in s:
    print("Selection patch already present in source; stopping.")
    raise SystemExit(0)
  raise SystemExit("Expected Attribute Table row block not found in source archive.")
s = s.replace(old_block, new_block, 1)

old_toolbar = """        toolbar.addView(tableAction("+ Field") { addField() })
        toolbar.addView(tableAction("Calculate") { calculateGeometryField() })
"""
new_toolbar = """        toolbar.addView(tableAction("+ Field") { addField() })
        toolbar.addView(tableAction("Calculate") { calculateGeometryField() })
        toolbar.addView(tableAction("Edit") {
            if (selectedLayer == active && selectedFeature in layer.features.indices) editFeature(active, selectedFeature)
            else message("Select a record first")
        })
"""
if old_toolbar not in s:
  raise SystemExit("Attribute Table toolbar insertion point not found.")
s = s.replace(old_toolbar, new_toolbar, 1)

old_footer = 'text = "Tap a record to edit  •  Changes are applied to the active layer"'
new_footer = 'text = "Tap a record to select and highlight it on the map  •  Long-press or use Edit to edit"'
if old_footer not in s:
  raise SystemExit("Attribute Table footer insertion point not found.")
s = s.replace(old_footer, new_footer, 1)

p.write_text(s, encoding="utf-8")
print("Synchronized map/table feature selection patch applied.")

# Selection extensions are applied by add-multi-select-attributes.py in the Android build workflow.
