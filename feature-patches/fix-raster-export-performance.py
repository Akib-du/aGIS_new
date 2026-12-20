from pathlib import Path
root = Path("agis14/app/src/main/java/com/agis/app")
main_path = root / "MainActivity.kt"
models_path = root / "GisModels.kt"
main = main_path.read_text(encoding="utf-8")
models = models_path.read_text(encoding="utf-8")
def once(src, old, new, label):
    n = src.count(old)
    if n != 1: raise SystemExit(f"{label}: expected one match, got {n}")
    return src.replace(old, new, 1)
if "private val rasterImportExecutor" not in main:
    main = once(main, "class MainActivity : Activity() {",
        "class MainActivity : Activity() {\n    private val rasterImportExecutor = java.util.concurrent.Executors.newSingleThreadExecutor()\n",
        "Raster import executor")
start = main.find("    private fun importRaster(file: File, displayName: String) {")
end = main.find("\n    private fun ", start + 1)
if start < 0 or end < 0: raise SystemExit("importRaster method missing")
block = main[start:end]
block = once(block, "GdalEngine.renderRaster(file.absolutePath, png.absolutePath)",
    "GdalEngine.renderRaster(file.absolutePath, png.absolutePath, maxDimension = 2048)", "Raster preview cap")
block = once(block,
    "                // Independently exercise the embedded Rasterio binding on the original source dataset.\n                val rasterioDetails = PythonEngine.rasterioMetadata(this, file.absolutePath)\n                val rasterioReady = !rasterioDetails.startsWith(\"Rasterio metadata failed:\")\n",
    "", "Remove redundant Rasterio scan")
block = once(block,
    'status.text = "Raster displayed • \${metadata.optInt("width")} × \${metadata.optInt("height")} preview pixels • Rasterio \${if (rasterioReady) "OK" else "ERROR"}"',
    'status.text = "Raster displayed • \${metadata.optInt("width")} × \${metadata.optInt("height")} preview pixels"',
    "Raster status")
if block.count("Thread {") != 1 or block.count("}.start()") != 1: raise SystemExit("import thread pattern changed")
block = block.replace("Thread {", "rasterImportExecutor.execute {", 1).replace("}.start()", "}", 1)
main = main[:start] + block + main[end:]
models = once(models, "var renderMaxDimension: Int = 4096", "var renderMaxDimension: Int = 2048", "Initial preview budget")
main = once(main, "feature.copy(geometry = feature.geometry.copy())", "feature", "Avoid deep geometry clone")
main = once(main, "private var pendingGeoJsonExport: String? = null",
    "private var pendingGeoJsonExportFile: File? = null", "GeoJSON pending file state")
sig = "    private fun saveGeoJson() {"
st = main.find(sig); en = main.find("\n    private fun ", st + 1)
if st < 0 or en < 0: raise SystemExit("saveGeoJson method missing")
method = r'''    private fun saveGeoJson() {
        if (layers.isEmpty()) { message("No vector layer to export"); return }
        val exportLayer = layerForCurrentSelection(layers[active])
        val output = File(cacheDir, "selected_export_\${System.currentTimeMillis()}.geojson")
        status.text = "Preparing selected GeoJSON export…"
        showToolProgress("Preparing selected features")
        Thread {
            val result = runCatching {
                output.writeText(GeoJson.encode(exportLayer), Charsets.UTF_8)
                check(output.isFile && output.length() > 0L) { "GeoJSON export produced an empty file" }
                output
            }
            runOnUiThread {
                hideToolProgress()
                result.onSuccess { file ->
                    pendingGeoJsonExportFile?.takeIf { it != file }?.delete()
                    pendingGeoJsonExportFile = file
                    startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "application/geo+json"
                        putExtra(Intent.EXTRA_TITLE, exportLayer.name + ".geojson")
                    }, saveCode)
                }.onFailure {
                    output.delete()
                    status.text = "GeoJSON export failed"
                    message("Could not prepare selected GeoJSON.\n\n\${it.message}")
                }
            }
        }.start()
    }'''
main = main[:st] + method + main[en:]
old = r'''saveCode -> {
                          val geoJson = pendingGeoJsonExport ?: GeoJson.encode(layerForCurrentSelection(layers[active]))
                          contentResolver.openOutputStream(uri)!!.use { it.write(geoJson.toByteArray(Charsets.UTF_8)) }
                          pendingGeoJsonExport = null
                          status.text = "GeoJSON exported"
                      }'''
new = r'''saveCode -> {
                          val exportFile = pendingGeoJsonExportFile
                              ?: throw IllegalStateException("Prepared GeoJSON export file is missing")
                          contentResolver.openOutputStream(uri)!!.use { output ->
                              exportFile.inputStream().use { input -> input.copyTo(output, 64 * 1024) }
                          }
                          exportFile.delete()
                          pendingGeoJsonExportFile = null
                          status.text = "GeoJSON exported"
                      }'''
main = once(main, old, new, "Stream GeoJSON file to SAF output")
main_path.write_text(main, encoding="utf-8")
models_path.write_text(models, encoding="utf-8")
assert "rasterImportExecutor.execute {" in main
assert "maxDimension = 2048" in main
assert "rasterioMetadata(this, file.absolutePath)" not in main
assert "pendingGeoJsonExportFile" in main
assert "feature.copy(geometry = feature.geometry.copy())" not in main
assert "var renderMaxDimension: Int = 2048" in models
print("Applied raster import throttling, 2048px preview cap, removed redundant Rasterio scan, shallow selected snapshots, and background/file-streamed GeoJSON export.")
