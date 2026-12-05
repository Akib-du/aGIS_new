from pathlib import Path

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = path.read_text(encoding="utf-8")

if "private val kmlToLayerCode = 32" not in source:
    marker = "    private val advancedFileCode = 31\n"
    if marker not in source:
        raise SystemExit("Could not locate request-code declarations")
    source = source.replace(marker, marker + "    private val kmlToLayerCode = 32\n", 1)

menu_start = source.find("private fun analysisMenu()")
menu_end = source.find("\n    private fun createLayer", menu_start)
if menu_start < 0 or menu_end < 0:
    raise SystemExit("Could not locate Analysis toolbox menu block")
menu = source[menu_start:menu_end]
if "kmlToLayerTool()" not in menu:
    import re
    menu_updated, count = re.subn(r"(\b8\s*->\s*)(?:openData|openKmlToLayer)\(\)", r"\1kmlToLayerTool()", menu, count=1)
    if count == 0:
        print("Analysis menu block was:")
        print(menu)
        raise SystemExit("Could not locate the KML to Layer menu action expression")
    source = source[:menu_start] + menu_updated + source[menu_end:]

if "private fun kmlToLayerTool()" not in source:
    marker = "    private fun openData() {"
    if marker not in source:
        raise SystemExit("Could not locate openData() insertion point")
    methods = r'''    private fun kmlToLayerTool() {
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf(
                "application/vnd.google-earth.kml+xml",
                "application/vnd.google-earth.kmz",
                "application/vnd.google-earth.kmz+xml",
                "application/zip",
                "application/x-zip-compressed",
                "application/octet-stream"
            ))
        }, kmlToLayerCode)
    }

    private fun importKmlKmzUri(uri: Uri) {
        val display = displayName(uri)
        val mime = (contentResolver.getType(uri) ?: "").lowercase(Locale.ROOT)
        status.text = "Converting KML/KMZ to layer • $display…"
        Thread {
            try {
                val local = copyUriToCache(uri, display)
                val isKml = display.lowercase(Locale.ROOT).endsWith(".kml") ||
                    mime.contains("google-earth.kml") || mime == "application/xml" || mime == "text/xml"
                val kmlFile = if (isKml) {
                    local
                } else {
                    val directory = File(cacheDir, "kml_to_layer_\${System.currentTimeMillis()}").apply { mkdirs() }
                    unzipSafely(local, directory)
                    directory.walkTopDown().firstOrNull { it.isFile && it.name.equals("doc.kml", true) }
                        ?: directory.walkTopDown().firstOrNull { it.isFile && it.extension.equals("kml", true) }
                        ?: throw IllegalArgumentException("No .kml file was found inside $display. A KMZ must contain doc.kml or another KML file.")
                }
                val layerName = display.substringBeforeLast('.').ifBlank { kmlFile.nameWithoutExtension }
                val layer = parseKml(kmlFile.readText(Charsets.UTF_8), layerName)
                if (layer.features.isEmpty()) {
                    throw IllegalArgumentException("KML was opened, but no supported Point, LineString or Polygon features were found.")
                }
                runOnUiThread {
                    addImportedVector(layer)
                    status.text = "KML to Layer completed • \${layer.features.size} features imported from $display"
                }
            } catch (e: Exception) {
                runOnUiThread {
                    status.text = "KML to Layer failed • $display"
                    message("Could not convert $display to a layer.\\n\\n\${e.message}")
                }
            }
        }.start()
    }

'''
    source = source.replace(marker, methods + marker, 1)

old_result = "                openCode -> {\n"
new_result = "                kmlToLayerCode -> importKmlKmzUri(uri)\n                openCode -> {\n"
if old_result in source and "kmlToLayerCode -> importKmlKmzUri(uri)" not in source:
    source = source.replace(old_result, new_result, 1)
elif "kmlToLayerCode -> importKmlKmzUri(uri)" not in source:
    raise SystemExit("Could not locate openCode result branch")

assert "8 -> kmlToLayerTool()" in source
assert "private fun importKmlKmzUri(uri: Uri)" in source
assert "kmlToLayerCode -> importKmlKmzUri(uri)" in source
path.write_text(source, encoding="utf-8")
print("Dedicated Toolbox KML to Layer KML/KMZ import path applied.")
