from pathlib import Path
import re

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = path.read_text(encoding="utf-8")

# The Storage Access Framework reports KMZ as several different MIME types
# depending on the provider. Keep the picker broad and include common aliases.
mime_marker = '"application/vnd.google-earth.kml+xml",'
extra_mimes = '"application/vnd.google-earth.kmz", "application/vnd.google-earth.kmz+xml", "application/zip", "application/x-zip-compressed", "application/octet-stream",'
if '"application/vnd.google-earth.kmz"' not in source:
    if mime_marker not in source:
        raise SystemExit("Could not find Open Data KML MIME filter")
    source = source.replace(mime_marker, mime_marker + " " + extra_mimes, 1)

# Treat KMZ as ZIP, but also inspect ordinary .zip files for KML before
# assuming they are shapefile archives. Some Android providers hide .kmz
# behind an application/zip MIME type or return a ZIP display name.
old_zip = """                    lower.endsWith(".zip") -> {
                        val directory = File(cacheDir, "shp_${System.currentTimeMillis()}").apply { mkdirs() }
                        unzipSafely(local, directory)
                        val shape = directory.walkTopDown().firstOrNull { it.isFile && it.extension.equals("shp", true) }
                        runOnUiThread {
                            if (shape == null) message("No .shp file was found in this ZIP. For shapefile import, ZIP the .shp, .shx, .dbf and .prj companion files together.")
                            else importOgrDataset(shape.absolutePath, shape.nameWithoutExtension,
                                sourceFormat = "Shapefile", sourceUri = uri, sourceContainerPath = directory.absolutePath)
                        }
                    }"""
new_zip = """                    lower.endsWith(".kmz") || lower.endsWith(".zip") -> {
                        val directory = File(cacheDir, "archive_${System.currentTimeMillis()}").apply { mkdirs() }
                        unzipSafely(local, directory)
                        val kml = directory.walkTopDown()
                            .firstOrNull { it.isFile && it.name.equals("doc.kml", true) }
                            ?: directory.walkTopDown().firstOrNull { it.isFile && it.extension.equals("kml", true) }
                        if (kml != null) {
                            val layer = parseKml(kml.readText(Charsets.UTF_8), name.substringBeforeLast('.'))
                            runOnUiThread {
                                if (layer.features.isEmpty()) message("A KML file was found in $name, but no supported Point, LineString or Polygon features could be read.")
                                else addImportedVector(layer)
                            }
                        } else if (lower.endsWith(".kmz")) {
                            runOnUiThread { message("This KMZ archive does not contain a .kml file.") }
                        } else {
                            val shape = directory.walkTopDown().firstOrNull { it.isFile && it.extension.equals("shp", true) }
                            runOnUiThread {
                                if (shape == null) message("No KML or shapefile was found in this ZIP.")
                                else importOgrDataset(shape.absolutePath, shape.nameWithoutExtension,
                                    sourceFormat = "Shapefile", sourceUri = uri, sourceContainerPath = directory.absolutePath)
                            }
                        }
                    }"""
if old_zip not in source:
    raise SystemExit("Could not find the original ZIP import branch")
source = source.replace(old_zip, new_zip, 1)

# Replace the minimal regex parser with a namespace/attribute-tolerant parser.
start = source.find("    private fun parseKml(source: String, name: String): GisLayer {")
end = source.find("    private fun importVectorFromDirectory", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate parseKml function boundaries")
parser = r'''    private fun parseKml(source: String, name: String): GisLayer {
        val factory = GeometryFactory()
        val features = mutableListOf<GisFeature>()
        val geometryRegex = Regex(
            "<(?:[A-Za-z0-9_.-]+:)?(Point|LineString|Polygon)\\b[^>]*>(.*?)</(?:[A-Za-z0-9_.-]+:)?\\1\\s*>",
            setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
        )
        val coordinatesRegex = Regex(
            "<(?:[A-Za-z0-9_.-]+:)?coordinates\\b[^>]*>(.*?)</(?:[A-Za-z0-9_.-]+:)?coordinates\\s*>",
            setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
        )
        geometryRegex.findAll(source).forEach { match ->
            val coordinateText = coordinatesRegex.find(match.groupValues[2])?.groupValues?.get(1) ?: ""
            val coords = coordinateText.trim().split(Regex("\\s+")).mapNotNull { token ->
                val values = token.split(",")
                if (values.size < 2) null
                else runCatching { Coordinate(values[0].trim().toDouble(), values[1].trim().toDouble()) }.getOrNull()
            }
            val geometry = when {
                match.groupValues[1].equals("Point", true) && coords.isNotEmpty() ->
                    factory.createPoint(coords.first())
                match.groupValues[1].equals("LineString", true) && coords.size >= 2 ->
                    factory.createLineString(coords.toTypedArray())
                match.groupValues[1].equals("Polygon", true) && coords.size >= 3 -> {
                    val closed = if (coords.first() == coords.last()) coords else coords + coords.first()
                    if (closed.size >= 4) factory.createPolygon(factory.createLinearRing(closed.toTypedArray())) else null
                }
                else -> null
            }
            if (geometry != null) features.add(GisFeature(geometry = geometry))
        }
        return GisLayer(name = name, geometryType = features.firstOrNull()?.geometry?.geometryType ?: "Geometry", features = features)
    }

'''
source = source[:start] + parser + source[end:]
path.write_text(source, encoding="utf-8")
print("Robust KMZ/KML archive import and geometry parsing applied")

# Rebuild marker: validate the current KMZ import implementation against the supplied Plot KMZ sample.
