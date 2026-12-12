from pathlib import Path

ROOT = Path('agis14')
MAIN = ROOT / 'app/src/main/java/com/agis/app/MainActivity.kt'
MANIFEST = ROOT / 'app/src/main/AndroidManifest.xml'
s = MAIN.read_text(encoding='utf-8')

old = '    private lateinit var workspace: LinearLayout\n\n    private fun dp(value: Int): Int'
new = '    private lateinit var workspace: LinearLayout\n    private var compactUi = false\n\n    private fun dp(value: Int): Int'
assert old in s
s = s.replace(old, new, 1)

old = '''        val screenWidthDp = resources.configuration.screenWidthDp.coerceAtLeast(600)
        val initialLeftWidth = (screenWidthDp * 0.22f).toInt().coerceIn(140, 220)
        val initialRightWidth = (screenWidthDp * 0.25f).toInt().coerceIn(160, 240)
        workspace.addView(leftPanel, LinearLayout.LayoutParams(dp(initialLeftWidth), -1))
        val leftGrip = splitter()
        workspace.addView(leftGrip, LinearLayout.LayoutParams(dp(16), -1))'''
new = '''        val screenWidthDp = resources.configuration.screenWidthDp.coerceAtLeast(320)
        compactUi = screenWidthDp < 600
        val compactPanelWidth = (screenWidthDp * 0.78f).toInt().coerceIn(220, 320)
        val initialLeftWidth = if (compactUi) compactPanelWidth else (screenWidthDp * 0.22f).toInt().coerceIn(140, 220)
        val initialRightWidth = if (compactUi) compactPanelWidth else (screenWidthDp * 0.25f).toInt().coerceIn(160, 240)
        if (compactUi) leftPanel.setPadding(dp(6), dp(5), dp(5), dp(4))
        workspace.addView(leftPanel, LinearLayout.LayoutParams(dp(initialLeftWidth), -1))
        val leftGrip = splitter()
        workspace.addView(leftGrip, LinearLayout.LayoutParams(dp(if (compactUi) 8 else 16), -1))'''
assert old in s
s = s.replace(old, new, 1)

old = '''        rightPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(dp(9), dp(7), dp(8), dp(5)); setBackgroundColor(uiPanel)
        }'''
new = '''        rightPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(if (compactUi) 6 else 9), dp(if (compactUi) 5 else 7), dp(if (compactUi) 5 else 8), dp(4))
            setBackgroundColor(uiPanel)
        }'''
assert old in s
s = s.replace(old, new, 1)

old = '''        workspace.addView(rightPanel, LinearLayout.LayoutParams(dp(initialRightWidth), -1))
        root.addView(workspace, LinearLayout.LayoutParams(-1, 0, 1f))'''
new = '''        workspace.addView(rightPanel, LinearLayout.LayoutParams(dp(initialRightWidth), -1))
        if (compactUi) {
            leftPanel.visibility = View.GONE
            leftGrip.visibility = View.GONE
            rightPanel.visibility = View.GONE
            rightGrip.visibility = View.GONE
        }
        root.addView(workspace, LinearLayout.LayoutParams(-1, 0, 1f))'''
assert old in s
s = s.replace(old, new, 1)

old = '''            "View" -> listOf(
                Triple("☷", "Contents") { leftPanel.visibility = View.VISIBLE }, Triple("▱", "Catalog") { openGdbFolder() },
                Triple("⚙", "Geoprocessing") { rightPanel.visibility = View.VISIBLE }, Triple("▦", "Table") { showTable() },'''
new = '''            "View" -> listOf(
                Triple("☷", "Contents") {
                    if (compactUi) {
                        val show = leftPanel.visibility != View.VISIBLE
                        rightPanel.visibility = View.GONE
                        workspace.getChildAt(3)?.visibility = View.GONE
                        leftPanel.visibility = if (show) View.VISIBLE else View.GONE
                        workspace.getChildAt(1)?.visibility = if (show) View.VISIBLE else View.GONE
                    } else { leftPanel.visibility = View.VISIBLE }
                }, Triple("▱", "Catalog") { openGdbFolder() },
                Triple("⚙", "Geoprocessing") {
                    if (compactUi) {
                        val show = rightPanel.visibility != View.VISIBLE
                        leftPanel.visibility = View.GONE
                        workspace.getChildAt(1)?.visibility = View.GONE
                        rightPanel.visibility = if (show) View.VISIBLE else View.GONE
                        workspace.getChildAt(3)?.visibility = if (show) View.VISIBLE else View.GONE
                    } else { rightPanel.visibility = View.VISIBLE }
                }, Triple("▦", "Table") { showTable() },'''
assert old in s
s = s.replace(old, new, 1)

old = '''        lastSketchTapTime = 0L
        renderSketchOverlay(); render()
        editSessionSnapshot = null'''
new = '''        lastSketchTapTime = 0L
        sketch.clear()
        renderSketchOverlay()
        editSessionSnapshot = null'''
assert old in s
s = s.replace(old, new, 1)

old = '''                val shpGroups = sourceLayers.filter { it.sourceFormat == "Shapefile" }.groupBy { it.sourceUri }
                val gdbGroups = sourceLayers.filter { it.sourceFormat == "FileGDB" }.groupBy { it.sourceTreeUri + "|" + it.sourceRelativePath }
                val stagedShp = mutableListOf<Triple<Uri, File, File>>()'''
new = '''                val encodedByLayer = sourceLayers.associateWith { layer -> GeoJson.encode(layer) }
                val shpGroups = sourceLayers.filter { it.sourceFormat == "Shapefile" }.groupBy { it.sourceUri }
                val gdbGroups = sourceLayers.filter { it.sourceFormat == "FileGDB" }.groupBy { it.sourceTreeUri + "|" + it.sourceRelativePath }
                val stagedShp = mutableListOf<Triple<Uri, File, File>>()'''
assert old in s
s = s.replace(old, new, 1)
s = s.replace('PythonEngine.overwriteVectorLayer(this, layer.sourcePath, layer.sourceLayerName, GeoJson.encode(layer))', 'PythonEngine.overwriteVectorLayer(this, layer.sourcePath, layer.sourceLayerName, encodedByLayer.getValue(layer))', 2)

old = '''                    contentResolver.openInputStream(uri)?.use { input -> backup.outputStream().use { input.copyTo(it) } }
                        ?: throw IllegalStateException("Could not back up the original Shapefile ZIP.")'''
new = '''                    contentResolver.openInputStream(uri)?.buffered(1024 * 1024)?.use { input ->
                        backup.outputStream().buffered(1024 * 1024).use { output -> input.copyTo(output, 1024 * 1024) }
                    } ?: throw IllegalStateException("Could not back up the original Shapefile ZIP.")'''
assert old in s
s = s.replace(old, new, 1)

old = '''        output.use { target -> source.inputStream().use { it.copyTo(target) }; target.flush() }'''
new = '''        output.buffered(1024 * 1024).use { target ->
            source.inputStream().buffered(1024 * 1024).use { input -> input.copyTo(target, 1024 * 1024) }
            target.flush()
        }'''
assert old in s
s = s.replace(old, new, 1)

old = '''                exportCode -> { val source = pendingExportFile ?: error("Export output is missing"); contentResolver.openOutputStream(uri)!!.use { output -> source.inputStream().use { it.copyTo(output) } }; status.text = "Export saved: ${displayName(uri)}"; pendingExportFile = null }'''
new = '''                exportCode -> {
                    val source = pendingExportFile ?: error("Export output is missing")
                    status.text = "Saving export package…"
                    showToolProgress("Copying Shapefile package")
                    Thread {
                        val copied = runCatching {
                            val output = contentResolver.openOutputStream(uri, "wt")
                                ?: throw IllegalStateException("The selected location is not writable")
                            output.buffered(1024 * 1024).use { target ->
                                source.inputStream().buffered(1024 * 1024).use { input -> input.copyTo(target, 1024 * 1024) }
                                target.flush()
                            }
                            displayName(uri)
                        }
                        runOnUiThread {
                            hideToolProgress()
                            copied.onSuccess { name ->
                                pendingExportFile = null
                                source.parentFile?.deleteRecursively()
                                status.text = "Export saved: $name"
                            }.onFailure { error ->
                                status.text = "Export save failed"
                                message("Could not save export package. Try another folder.\\n\\n${error.message}")
                            }
                        }
                    }.start()
                }'''
assert old in s
s = s.replace(old, new, 1)

MAIN.write_text(s, encoding='utf-8')

m = MANIFEST.read_text(encoding='utf-8')
old = '<activity android:name=".MainActivity" android:screenOrientation="landscape" android:configChanges="orientation|screenSize|keyboardHidden" android:exported="true">'
new = '<activity android:name=".MainActivity" android:exported="true">'
assert old in m
MANIFEST.write_text(m.replace(old, new, 1), encoding='utf-8')
print('Responsive UI + edit save + buffered ZIP export optimizations applied.')
