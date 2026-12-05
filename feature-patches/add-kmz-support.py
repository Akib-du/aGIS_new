from pathlib import Path

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = path.read_text(encoding="utf-8")

# Android document providers use different MIME labels for KMZ archives.
if "application/vnd.google-earth.kmz" not in source:
    marker = '"application/vnd.google-earth.kml+xml",'
    if marker not in source:
        raise SystemExit("Could not find KML MIME entry")
    source = source.replace(
        marker,
        marker + ' "application/vnd.google-earth.kmz", "application/vnd.google-earth.kmz+xml", "application/x-zip-compressed",',
        1,
    )

# KMZ is a ZIP container; extract it and import its doc.kml (or first KML file).
if 'lower.endsWith(".kmz")' not in source:
    marker = '                    lower.endsWith(".gpkg") ->'
    if marker not in source:
        raise SystemExit("Could not find GeoPackage import branch")
    kmz_branch = """                    lower.endsWith(".kmz") -> {
                        val directory = File(cacheDir, "kmz_${System.currentTimeMillis()}").apply { mkdirs() }
                        unzipSafely(local, directory)
                        val kml = directory.walkTopDown()
                            .firstOrNull { it.isFile && it.name.equals("doc.kml", true) }
                            ?: directory.walkTopDown().firstOrNull { it.isFile && it.extension.equals("kml", true) }
                        if (kml == null) {
                            runOnUiThread { message("This KMZ archive does not contain a KML file.") }
                        } else {
                            val layer = parseKml(kml.readText(Charsets.UTF_8), name.removeSuffix(".kmz"))
                            runOnUiThread { addImportedVector(layer) }
                        }
                    }
"""
    source = source.replace(marker, kmz_branch + marker, 1)


# Preserve polygon geometry from common KMZ/KML exports as well as points and lines.
if "Point|LineString|Polygon" not in source:
    source = source.replace(
        'Regex("<(Point|LineString)>.*?<coordinates>(.*?)</\\\\1>"',
        'Regex("<(Point|LineString|Polygon)>.*?<coordinates>(.*?)</\\\\1>"',
        1,
    )
    old_geometry = """val geometry = if (match.groupValues[1].equals("Point", true)) factory.createPoint(coords.first())
                    else if (coords.size >= 2) factory.createLineString(coords.toTypedArray()) else null"""
    new_geometry = """val geometry = when {
                    match.groupValues[1].equals("Point", true) -> factory.createPoint(coords.first())
                    match.groupValues[1].equals("LineString", true) && coords.size >= 2 ->
                        factory.createLineString(coords.toTypedArray())
                    match.groupValues[1].equals("Polygon", true) && coords.size >= 3 -> {
                        val closed = if (coords.first() == coords.last()) coords else coords + coords.first()
                        if (closed.size >= 4) factory.createPolygon(factory.createLinearRing(closed.toTypedArray())) else null
                    }
                    else -> null
                }"""
    if old_geometry not in source:
        raise SystemExit("Could not find the existing KML geometry parser")
    source = source.replace(old_geometry, new_geometry, 1)

path.write_text(source, encoding="utf-8")
print("KMZ picker/import support applied")
