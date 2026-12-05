from pathlib import Path

p = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
s = p.read_text(encoding="utf-8")

needle = "    private var selectedFeature = -1\n"
replacement = needle + "    private val selectedFeatureIndices = linkedSetOf<Int>()\n    private var multiSelectMode = false\n"
if "private val selectedFeatureIndices" not in s:
    if needle not in s:
        raise SystemExit("Could not find selectedFeature state declaration.")
    s = s.replace(needle, replacement, 1)

# Any old single-feature reset must also clear the set-based selection.
updated_lines = []
for line in s.splitlines():
    if "selectedFeature = -1" in line and "private var selectedFeature" not in line and "selectedFeatureIndices.clear()" not in line:
        line = line.replace("selectedFeature = -1", "selectedFeature = -1; selectedFeatureIndices.clear(); multiSelectMode = false")
    updated_lines.append(line)
s = "\n".join(updated_lines) + "\n"

old_render = """        if (selectedLayer in layers.indices && selectedFeature in layers[selectedLayer].features.indices) {
            val feature = layers[selectedLayer].features[selectedFeature]
            val selectedJson = GeoJson.encode(GisLayer(name = "selected", geometryType = feature.geometry.geometryType,
                features = mutableListOf(feature.copy(geometry = feature.geometry.copy()))))
"""
new_render = """        val validSelectedFeatureIndices = if (selectedLayer in layers.indices)
            selectedFeatureIndices.filter { it in layers[selectedLayer].features.indices } else emptyList()
        if (selectedLayer in layers.indices && validSelectedFeatureIndices.isNotEmpty()) {
            val selectedLayerData = layers[selectedLayer]
            val feature = selectedLayerData.features.getOrNull(selectedFeature)
                ?: selectedLayerData.features[validSelectedFeatureIndices.first()]
            val selectedJson = GeoJson.encode(GisLayer(name = "selected", geometryType = selectedLayerData.geometryType,
                features = validSelectedFeatureIndices.map { index ->
                    val selected = selectedLayerData.features[index]
                    selected.copy(geometry = selected.geometry.copy())
                }.toMutableList()))
"""
if old_render in s:
    s = s.replace(old_render, new_render, 1)
elif "validSelectedFeatureIndices" not in s:
    raise SystemExit("Could not find the map selection highlight block.")

old_layer_click = 'setOnClickListener { active = index; selectedLayer = index; status.text = "Active layer: ${layer.name}" }'
new_layer_click = """setOnClickListener {
                        if (selectedLayer != index) {
                            selectedFeatureIndices.clear(); selectedFeature = -1; multiSelectMode = false
                        }
                        active = index; selectedLayer = index; status.text = "Active layer: ${layer.name}"
                    }"""
if old_layer_click in s:
    s = s.replace(old_layer_click, new_layer_click, 1)

table_start = s.find("        fun cell(text: String, header: Boolean, selected: Boolean = false)")
table_end = s.find("        horizontal.addView(table); panel.addView(horizontal, LinearLayout.LayoutParams(-1, 0, 1f))", table_start)
if table_start < 0 or table_end < 0:
    raise SystemExit("Could not find the synchronized Attribute Table rows block.")

new_table = """        fun cell(text: String, header: Boolean, selected: Boolean = false): TextView = TextView(this).apply {
            this.text = text; textSize = if (header) 11f else 12f
            setTextColor(0xff263b50.toInt())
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
        fun refreshTableSelection() {
            tableRows.forEachIndexed { index, entry ->
                val selected = selectedLayer == active && index in selectedFeatureIndices
                val base = if (index % 2 == 0) 0xffffffff.toInt() else 0xfff3f6f9.toInt()
                entry.first.setBackgroundColor(if (selected) 0xffffdf9e.toInt() else base)
                entry.second.forEach { it.setBackgroundColor(if (selected) 0xffffdf9e.toInt() else base) }
            }
            val selectedCount = if (selectedLayer == active) selectedFeatureIndices.size else 0
            count.text = "${layer.features.size} records  •  ${fields.size} fields  •  $selectedCount selected"
        }
        layer.features.forEachIndexed { rowIndex, feature ->
            val initiallySelected = selectedLayer == active && rowIndex in selectedFeatureIndices
            val rowCells = mutableListOf<TextView>()
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; isClickable = true; isFocusable = true }
            fields.forEach { field ->
                val valueCell = cell(feature.attributes[field] ?: "", false, initiallySelected)
                rowCells.add(valueCell)
                row.addView(valueCell)
            }
            row.setBackgroundColor(if (initiallySelected) 0xffffdf9e.toInt() else if (rowIndex % 2 == 0) 0xffffffff.toInt() else 0xfff3f6f9.toInt())
            row.setOnClickListener {
                if (multiSelectMode && selectedLayer == active) {
                    if (!selectedFeatureIndices.add(rowIndex)) selectedFeatureIndices.remove(rowIndex)
                } else {
                    selectedFeatureIndices.clear()
                    selectedFeatureIndices.add(rowIndex)
                    multiSelectMode = false
                }
                selectedLayer = active
                selectedFeature = if (rowIndex in selectedFeatureIndices) rowIndex else selectedFeatureIndices.lastOrNull() ?: -1
                render()
                refreshTableSelection()
                status.text = if (multiSelectMode) "Multi-select • ${selectedFeatureIndices.size} selected"
                    else "Selected ${layer.name} • feature ${rowIndex + 1}"
            }
            row.setOnLongClickListener {
                if (selectedLayer != active) selectedFeatureIndices.clear()
                selectedLayer = active
                multiSelectMode = true
                selectedFeatureIndices.add(rowIndex)
                selectedFeature = rowIndex
                render()
                refreshTableSelection()
                status.text = "Multi-select mode • ${selectedFeatureIndices.size} selected"
                true
            }
            tableRows.add(row to rowCells)
            table.addView(row)
        }
        val selectionActions = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL
        }
        val selectionScroll = HorizontalScrollView(this).apply {
            isHorizontalScrollBarEnabled = true
            addView(selectionActions)
        }
        selectionActions.addView(tableAction("Select By Attributes") {
            selectByAttributes { refreshTableSelection() }
        })
        selectionActions.addView(tableAction("Single") {
            val keep = if (selectedLayer == active)
                selectedFeature.takeIf { it in selectedFeatureIndices } ?: selectedFeatureIndices.lastOrNull()
            else null
            selectedFeatureIndices.clear()
            if (keep != null) selectedFeatureIndices.add(keep)
            selectedLayer = active
            selectedFeature = keep ?: -1
            multiSelectMode = false
            render(); refreshTableSelection()
            status.text = if (keep == null) "Single-select mode" else "Single-select • feature ${keep + 1}"
        })
        selectionActions.addView(tableAction("Clear Selection") {
            selectedFeatureIndices.clear()
            selectedLayer = active
            selectedFeature = -1
            multiSelectMode = false
            render(); refreshTableSelection()
            status.text = "Selection cleared"
        })
        selectionActions.addView(tableAction("Edit") {
            if (selectedLayer == active && selectedFeatureIndices.size == 1 &&
                selectedFeature in layer.features.indices) editFeature(active, selectedFeature)
            else if (selectedFeatureIndices.size > 1) message("Edit one feature at a time. Select a single record first.")
            else message("Select a record first")
        })
        panel.addView(selectionScroll, LinearLayout.LayoutParams(-1, dp(44)))
"""
s = s[:table_start] + new_table + s[table_end:]

old_edit_button = """        toolbar.addView(tableAction("Edit") {
            if (selectedLayer == active && selectedFeature in layer.features.indices) editFeature(active, selectedFeature)
            else message("Select a record first")
        })
"""
if old_edit_button in s:
    s = s.replace(old_edit_button, "", 1)

old_footer = 'text = "Tap a record to select and highlight it on the map  •  Long-press or use Edit to edit"'
new_footer = 'text = "Tap to select • Long-press to start multi-select • Tap rows to add/remove • Select By Attributes for queries"'
if old_footer in s:
    s = s.replace(old_footer, new_footer, 1)
elif 'Long-press to start multi-select' not in s:
    raise SystemExit("Could not find the Attribute Table footer text.")

old_edit_save = "                selectedLayer = layerIndex; selectedFeature = featureIndex\n"
new_edit_save = """                selectedLayer = layerIndex; selectedFeature = featureIndex
                selectedFeatureIndices.clear(); selectedFeatureIndices.add(featureIndex); multiSelectMode = false
"""
if old_edit_save in s:
    s = s.replace(old_edit_save, new_edit_save, 1)

old_identify = '.setPositiveButton("Edit") { _, _ -> active = layerIndex; selectedLayer = layerIndex; selectedFeature = featureIndex; editFeature(layerIndex, featureIndex) }'
new_identify = """.setPositiveButton("Edit") { _, _ ->
                    active = layerIndex; selectedLayer = layerIndex; selectedFeature = featureIndex
                    selectedFeatureIndices.clear(); selectedFeatureIndices.add(featureIndex); multiSelectMode = false
                    editFeature(layerIndex, featureIndex)
                }"""
if old_identify in s:
    s = s.replace(old_identify, new_identify, 1)

old_map_select = """        selectedLayer = best!!.first; selectedFeature = best!!.second; active = selectedLayer
        status.text = "Selected ${layers[selectedLayer].name} • feature ${selectedFeature + 1}"
"""
new_map_select = """        val hitLayer = best!!.first
        val hitFeature = best!!.second
        if (multiSelectMode && selectedLayer == hitLayer) {
            if (!selectedFeatureIndices.add(hitFeature)) selectedFeatureIndices.remove(hitFeature)
        } else {
            selectedFeatureIndices.clear()
            selectedFeatureIndices.add(hitFeature)
            multiSelectMode = false
        }
        selectedLayer = hitLayer; active = selectedLayer
        selectedFeature = if (hitFeature in selectedFeatureIndices) hitFeature else selectedFeatureIndices.lastOrNull() ?: -1
        status.text = if (multiSelectMode) "Multi-select • ${selectedFeatureIndices.size} selected"
            else "Selected ${layers[selectedLayer].name} • feature ${selectedFeature + 1}"
"""
if old_map_select in s:
    s = s.replace(old_map_select, new_map_select, 1)
elif "val hitLayer = best!!.first" not in s:
    raise SystemExit("Could not find map feature selection assignment.")

query_anchor = "    private fun editSelectedFeature() {\n"
query_code = """    private fun selectByAttributes(onSelectionChanged: () -> Unit) {
        if (layers.isEmpty()) { message("Load a vector layer first"); return }
        val layerIndex = active.coerceIn(0, layers.lastIndex)
        val layer = layers[layerIndex]
        val fields = layer.features.flatMap { it.attributes.keys }.distinct()
        if (fields.isEmpty()) { message("The active layer has no attribute fields"); return }

        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(10), dp(8), dp(10), dp(8))
        }
        panel.addView(TextView(this).apply {
            text = "Build a query using attribute fields. Use % and _ wildcards with LIKE."
            textSize = 11f; setTextColor(0xff526579.toInt()); setPadding(0, 0, 0, dp(6))
        })
        val selectionModes = listOf("Select", "Add to Selection", "Remove from Selection", "Select from Current Selection")
        val selectionMode = Spinner(this).apply {
            adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, selectionModes)
        }
        panel.addView(TextView(this).apply { text = "Selection method"; textSize = 11f; setTextColor(0xff526579.toInt()) })
        panel.addView(selectionMode)
        val operators = listOf("=", "≠", ">", "≥", "<", "≤", "LIKE", "IS NULL", "IS NOT NULL")
        val clauses = mutableListOf<Triple<Spinner, Spinner, EditText>>()
        val connectors = mutableListOf<Spinner>()
        fun addClause() {
            if (clauses.size >= 6) { message("A query can contain up to six conditions"); return }
            if (clauses.isNotEmpty()) {
                val connectorRow = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
                connectorRow.addView(TextView(this).apply {
                    text = "Combine with"; textSize = 11f; setTextColor(0xff526579.toInt())
                })
                val connector = Spinner(this).apply {
                    adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, listOf("AND", "OR"))
                }
                connectorRow.addView(connector, LinearLayout.LayoutParams(dp(110), dp(42)))
                panel.addView(connectorRow)
                connectors.add(connector)
            }
            val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.CENTER_VERTICAL }
            val field = Spinner(this).apply {
                adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, fields)
            }
            val operator = Spinner(this).apply {
                adapter = ArrayAdapter(this@MainActivity, android.R.layout.simple_spinner_dropdown_item, operators)
            }
            val value = EditText(this).apply {
                hint = "Value"; textSize = 12f; isSingleLine = true
                inputType = android.text.InputType.TYPE_CLASS_TEXT
                setPadding(dp(5), 0, dp(5), 0)
            }
            row.addView(field, LinearLayout.LayoutParams(0, dp(46), 1.25f))
            row.addView(operator, LinearLayout.LayoutParams(0, dp(46), 1.0f))
            row.addView(value, LinearLayout.LayoutParams(0, dp(46), 1.15f))
            panel.addView(row)
            clauses.add(Triple(field, operator, value))
        }
        addClause()
        val addCondition = Button(this).apply {
            text = "Add condition"; isAllCaps = false
            setOnClickListener { addClause() }
        }
        panel.addView(addCondition)
        val scroll = ScrollView(this).apply { addView(panel) }
        val dialog = AlertDialog.Builder(this).setTitle("Select By Attributes")
            .setView(scroll).setPositiveButton("Apply", null).setNegativeButton("Cancel", null).create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val queryClauses = clauses.map { clause ->
                    Triple(
                        clause.first.selectedItem?.toString().orEmpty(),
                        clause.second.selectedItem?.toString().orEmpty(),
                        clause.third.text.toString()
                    )
                }
                fun clauseMatches(featureIndex: Int, clause: Triple<String, String, String>): Boolean {
                    val raw = layer.features[featureIndex].attributes[clause.first]
                    val actual = raw?.trim().orEmpty()
                    val expected = clause.third.trim()
                    val op = clause.second
                    if (op == "IS NULL") return raw.isNullOrBlank()
                    if (op == "IS NOT NULL") return !raw.isNullOrBlank()
                    val numericA = actual.toDoubleOrNull()
                    val numericB = expected.toDoubleOrNull()
                    val comparison = if (numericA != null && numericB != null)
                        numericA.compareTo(numericB) else actual.compareTo(expected, ignoreCase = true)
                    return when (op) {
                        "=" -> actual.equals(expected, ignoreCase = true)
                        "≠" -> !actual.equals(expected, ignoreCase = true)
                        ">" -> comparison > 0
                        "≥" -> comparison >= 0
                        "<" -> comparison < 0
                        "≤" -> comparison <= 0
                        "LIKE" -> {
                            val pattern = buildString {
                                append("^")
                                expected.forEach { character ->
                                    when (character) {
                                        '%' -> append(".*")
                                        '_' -> append(".")
                                        else -> append(Regex.escape(character.toString()))
                                    }
                                }
                                append("$")
                            }
                            Regex(pattern, setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)).matches(actual)
                        }
                        else -> false
                    }
                }
                val current = if (selectedLayer == layerIndex) selectedFeatureIndices.toSet() else emptySet()
                val candidates = if (selectionMode.selectedItemPosition == 3) current.sorted() else layer.features.indices.toList()
                val matches = candidates.filter { featureIndex ->
                    if (queryClauses.isEmpty()) false else {
                        var result = clauseMatches(featureIndex, queryClauses.first())
                        for (i in 1 until queryClauses.size) {
                            val next = clauseMatches(featureIndex, queryClauses[i])
                            result = if (connectors[i - 1].selectedItem?.toString() == "OR") result || next else result && next
                        }
                        result
                    }
                }.toSet()
                val result = when (selectionMode.selectedItemPosition) {
                    1 -> current + matches
                    2 -> current - matches
                    else -> matches
                }
                selectedLayer = layerIndex
                selectedFeatureIndices.clear(); selectedFeatureIndices.addAll(result)
                selectedFeature = result.lastOrNull() ?: -1
                multiSelectMode = result.size > 1
                render()
                status.text = "${result.size} of ${layer.features.size} features selected by attributes"
                onSelectionChanged()
                dialog.dismiss()
            }
        }
        dialog.show()
    }

"""
if "private fun selectByAttributes(onSelectionChanged: () -> Unit)" not in s:
    if query_anchor not in s:
        raise SystemExit("Could not locate insertion point for Select By Attributes.")
    s = s.replace(query_anchor, query_code + query_anchor, 1)

p.write_text(s, encoding="utf-8")
print("Multi-select, map highlighting, and Select By Attributes patch applied.")
