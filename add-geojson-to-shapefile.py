from pathlib import Path

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
s = path.read_text(encoding="utf-8")

if "private val geoJsonToShapefileCode = 33" not in s:
    marker = "    private val kmlToLayerCode = 32\n"
    if marker not in s:
        raise SystemExit("Could not find KML-to-Layer request-code declaration")
    s = s.replace(marker, marker + "    private val geoJsonToShapefileCode = 33\n", 1)

result_marker = "                kmlToLayerCode -> importKmlKmzUri(uri)\n"
if "geoJsonToShapefileCode -> convertGeoJsonToShapefile(uri)" not in s:
    if result_marker not in s:
        raise SystemExit("Could not find the KML-to-Layer activity-result branch")
    s = s.replace(result_marker, result_marker + "                geoJsonToShapefileCode -> convertGeoJsonToShapefile(uri)\n", 1)

menu_old = '        "Raster → Polygon (GeoPackage)", "Vector → Raster (GeoTIFF)"\n'
menu_new = '        "Raster → Polygon (GeoPackage)", "Vector → Raster (GeoTIFF)", "GeoJSON → Shapefile (ZIP)"\n'
if '"GeoJSON → Shapefile (ZIP)"' not in s:
    if menu_old not in s:
        raise SystemExit("Could not find the Conversion Toolbox menu list")
    s = s.replace(menu_old, menu_new, 1)

menu_route = "            7 -> vectorToRasterTool()\n"
if "            8 -> geoJsonToShapefileTool()" not in s:
    if menu_route not in s:
        raise SystemExit("Could not find the final Conversion Toolbox menu action")
    s = s.replace(menu_route, menu_route + "            8 -> geoJsonToShapefileTool()\n", 1)

catalog_marker = '        Triple("Conversion", "Vector to GeoJSON", "Export GeoJSON."),\n'
if 'Triple("Conversion", "GeoJSON to Shapefile"' not in s:
    if catalog_marker not in s:
        raise SystemExit("Could not find the Conversion geoprocessing catalog insertion point")
    s = s.replace(
        catalog_marker,
        catalog_marker + '        Triple("Conversion", "GeoJSON to Shapefile", "Convert an external GeoJSON file into a Shapefile ZIP package."),\n',
        1
    )

route_marker = '            "KML to Layer" -> openKmlToLayer()\n'
if '"GeoJSON to Shapefile" -> geoJsonToShapefileTool()' not in s:
    if route_marker not in s:
        raise SystemExit("Could not find the KML-to-Layer geoprocessing action")
    s = s.replace(route_marker, route_marker + '            "GeoJSON to Shapefile" -> geoJsonToShapefileTool()\n', 1)

method_anchor = '    private fun conversionToolbox() = menu("Conversion Toolbox", listOf(\n'
methods = r'''    private fun geoJsonToShapefileTool() {
        startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
            addCategory(Intent.CATEGORY_OPENABLE)
            type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf(
                "application/geo+json",
                "application/json",
                "text/json",
                "application/octet-stream"
            ))
        }, geoJsonToShapefileCode)
    }

    private fun convertGeoJsonToShapefile(uri: Uri) {
        val display = displayName(uri)
        val lower = display.lowercase(Locale.ROOT)
        if (!lower.endsWith(".geojson") && !lower.endsWith(".json")) {
            message("Select a .geojson or .json file. The selected file is: $display")
            return
        }
        status.text = "Converting GeoJSON to Shapefile • $display…"
        showToolProgress("GeoJSON to Shapefile")
        Thread {
            val result = runCatching {
                val local = copyUriToCache(uri, display)
                val json = local.readText(Charsets.UTF_8)
                val layerName = display.substringBeforeLast('.').ifBlank { "GeoJSON" }
                val layer = GeoJson.parse(json, layerName)
                require(layer.features.isNotEmpty()) { "The GeoJSON file contains no features." }
                val outputDir = File(cacheDir, "geojson_to_shapefile_${System.currentTimeMillis()}").apply { mkdirs() }
                val archivePath = PythonEngine.exportVector(
                    this@MainActivity,
                    GeoJson.encode(layer),
                    layer.name,
                    outputDir.absolutePath,
                    "Shapefile"
                )
                val archive = File(archivePath)
                require(archive.isFile && archive.length() > 0L) { "OGR did not create a Shapefile ZIP package." }
                archive to layer.features.size
            }
            runOnUiThread {
                hideToolProgress()
                result.onSuccess { (archive, featureCount) ->
                    pendingExportFile = archive
                    startActivityForResult(Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "application/zip"
                        putExtra(Intent.EXTRA_TITLE, archive.name)
                    }, exportCode)
                    status.text = "GeoJSON converted • $featureCount features • choose where to save the Shapefile ZIP"
                }.onFailure { error ->
                    status.text = "GeoJSON to Shapefile failed"
                    message("Could not convert $display to Shapefile.\n\n${error.message ?: "Unknown conversion error"}")
                }
            }
        }.start()
    }

'''
if "private fun convertGeoJsonToShapefile(uri: Uri)" not in s:
    if method_anchor not in s:
        raise SystemExit("Could not find Conversion Toolbox function insertion point")
    s = s.replace(method_anchor, methods + method_anchor, 1)

required = [
    "private val geoJsonToShapefileCode = 33",
    "geoJsonToShapefileCode -> convertGeoJsonToShapefile(uri)",
    '"GeoJSON → Shapefile (ZIP)"',
    '"GeoJSON to Shapefile" -> geoJsonToShapefileTool()',
    "private fun geoJsonToShapefileTool()",
    "private fun convertGeoJsonToShapefile(uri: Uri)",
    'PythonEngine.exportVector('
]
for token in required:
    if token not in s:
        raise SystemExit(f"GeoJSON-to-Shapefile patch validation failed: {token}")

path.write_text(s, encoding="utf-8")
print("GeoJSON to Shapefile Toolbox tool applied (GeoJSON parser + OGR Shapefile ZIP exporter).")
