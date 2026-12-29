from pathlib import Path

root = Path("agis14")
mp = root / "app/src/main/java/com/agis/app/MainActivity.kt"
gp = root / "app/build.gradle.kts"
main, gradle = mp.read_text(encoding="utf-8"), gp.read_text(encoding="utf-8")

def replace_once(src, old, new, label):
    n = src.count(old)
    if n == 0 and new in src: return src
    if n != 1: raise SystemExit(f"{label}: expected one match, found {n}")
    return src.replace(old, new, 1)

if "org.apache.commons:commons-compress" not in gradle:
    gradle = replace_once(gradle,
        '    implementation("org.locationtech.jts:jts-core:1.20.0")',
        '    implementation("org.locationtech.jts:jts-core:1.20.0")\n'
        '    implementation("org.apache.commons:commons-compress:1.27.1")\n'
        '    implementation("org.tukaani:xz:1.10")', "7z dependencies")

dispatch = '                    lower.endsWith(".gpkg") -> runOnUiThread { importOgrDataset(local.absolutePath, name) }'
if 'lower.endsWith(".mpk") || lower.endsWith(".mpkx")' not in main:
    if main.count(dispatch) != 1:
        raise SystemExit(f"MPK import dispatch anchor: expected one exact .gpkg branch, found {main.count(dispatch)}")
    main = main.replace(dispatch, dispatch + '\n                    lower.endsWith(".mpk") || lower.endsWith(".mpkx") -> importMpkPackage(local, uri, name)', 1)


methods = r'''    /** Signature-detected ArcGIS MPK/MPKX reader: ZIP or 7z container. */
    private fun importMpkPackage(archive: File, sourceUri: Uri, displayName: String) {
        val output = File(cacheDir, "mpk_${System.currentTimeMillis()}").apply { mkdirs() }
        status.text = "Inspecting ArcGIS package • $displayName"
        Thread {
            try {
                val sig = ByteArray(6)
                archive.inputStream().use { it.read(sig) }
                val seven = sig.size >= 6 && sig[0] == 0x37.toByte() && sig[1] == 0x7A.toByte() &&
                    sig[2] == 0xBC.toByte() && sig[3] == 0xAF.toByte() && sig[4] == 0x27.toByte() && sig[5] == 0x1C.toByte()
                val zip = sig.size >= 4 && sig[0] == 0x50.toByte() && sig[1] == 0x4B.toByte()
                require(seven || zip) { "Unsupported MPK container: expected ZIP or 7z." }
                if (seven) extractSevenZipSafely(archive, output) else unzipSafely(archive, output)

                val datasets = mutableListOf<File>()
                output.walkTopDown().onEnter { d -> d == output || !d.name.endsWith(".gdb", true) }
                    .forEach { f ->
                        if (f.isDirectory && f.name.endsWith(".gdb", true)) datasets.add(f)
                        else if (f.isFile && f.extension.lowercase(Locale.ROOT) in setOf("shp","gpkg","tif","tiff","img","vrt")) datasets.add(f)
                    }
                val mxds = output.walkTopDown().count { it.isFile && it.extension.equals("mxd", true) }
                runOnUiThread {
                    if (datasets.isEmpty()) {
                        val note = if (mxds > 0) "Found $mxds MXD document(s), but no standalone datasets. This importer reads package data; full MXD cartographic-document parsing is not yet supported." else "No supported vector or raster dataset was found."
                        message("ArcGIS package extracted.\n\n$note")
                        status.text = "ArcGIS package inspected • no importable datasets"
                    } else {
                        val labels = datasets.map { f ->
                            val kind = when {
                                f.isDirectory -> "File Geodatabase"
                                f.extension.equals("shp", true) -> "Shapefile"
                                f.extension.equals("gpkg", true) -> "GeoPackage"
                                else -> "Raster"
                            }
                            "$kind • ${f.name}"
                        }.toTypedArray()
                        val note = if (mxds > 0) "\n\n$mxds MXD document(s) detected. Data import is supported; MXD symbology/labels are not fully restored yet." else ""
                        AlertDialog.Builder(this).setTitle("Datasets in $displayName")
                            .setMessage("${datasets.size} dataset(s) found.$note\n\nChoose a dataset to add:")
                            .setItems(labels) { _, i ->
                                val f = datasets[i]
                                when {
                                    f.isDirectory -> importOgrDataset(f.absolutePath, f.nameWithoutExtension, "FileGDB", sourceUri, output.absolutePath)
                                    f.extension.equals("shp", true) -> importOgrDataset(f.absolutePath, f.nameWithoutExtension, "Shapefile", sourceUri, output.absolutePath)
                                    f.extension.equals("gpkg", true) -> importOgrDataset(f.absolutePath, f.nameWithoutExtension, "GeoPackage", sourceUri, output.absolutePath)
                                    else -> importRaster(f, f.name)
                                }
                            }.setNegativeButton("Cancel", null).show()
                        status.text = "ArcGIS package ready • ${datasets.size} dataset(s)"
                    }
                }
            } catch (e: Exception) {
                runOnUiThread { status.text = "MPK import failed: ${e.message}"; message("Could not import $displayName.\n\n${e.message}") }
            }
        }.start()
    }

    /** ZIP-slip protection plus entry/count/expanded-size limits for 7z packages. */
    private fun extractSevenZipSafely(archive: File, target: File) {
        val rootPath = target.canonicalPath + File.separator
        var total = 0L
        var count = 0
        val buffer = ByteArray(64 * 1024)
        org.apache.commons.compress.archivers.sevenz.SevenZFile.builder().setFile(archive).get().use { seven ->
            var entry = seven.nextEntry
            while (entry != null) {
                count++
                require(count <= 50000) { "Archive contains too many entries" }
                val out = File(target, entry.name).canonicalFile
                require(out.path.startsWith(rootPath)) { "Unsafe path in 7z archive" }
                if (entry.isDirectory) out.mkdirs() else {
                    out.parentFile?.mkdirs()
                    out.outputStream().buffered().use { stream ->
                        var size = 0L
                        var n = seven.read(buffer)
                        while (n >= 0) {
                            if (n > 0) {
                                size += n; total += n
                                require(size <= 512L * 1024L * 1024L) { "An archive entry exceeds 512 MB" }
                                require(total <= 2L * 1024L * 1024L * 1024L) { "Package exceeds 2 GB expanded size" }
                                stream.write(buffer, 0, n)
                            }
                            n = seven.read(buffer)
                        }
                    }
                }
                entry = seven.nextEntry
            }
        }
    }

'''
if "private fun importMpkPackage(" not in main:
    main = replace_once(main,
        '    private fun importOgrDataset(path: String, display: String, sourceFormat: String = "",',
        methods + '    private fun importOgrDataset(path: String, display: String, sourceFormat: String = "",',
        "MPK importer methods")


# Make the About panel identify the exact installed build.
about_anchor = 'Triple("ⓘ", "About aGIS") { message("aGIS • A mobile GIS workspace for viewing, managing, analysing and exporting spatial data.") }'
about_replacement = r'''Triple("ⓘ", "About aGIS") { val packageInfo = packageManager.getPackageInfo(packageName, 0); /* BuildConfig.VERSION_CODE is not generated in this module. */ message("aGIS • Mobile GIS workspace\nVersion: ${packageInfo.versionName ?: "unknown"}\nBuild: ${packageInfo.versionCode}\nPackage: $packageName\n\nViewing, managing, analysing and exporting spatial data.") }'''
if about_anchor in main:
    main = main.replace(about_anchor, about_replacement, 1)
elif "packageManager.getPackageInfo(packageName, 0)" not in main:
    raise SystemExit("About aGIS menu entry was not found; cannot add build identity")

# Temporary project-only vector layers are valid edit targets. The source archive
# has changed indentation/formatting over time, so anchor on the function and
# its snapshot statement rather than matching a brittle multi-line block.
import re
fn = main.find("private fun beginEditingSession()")
if fn < 0:
    raise SystemExit("beginEditingSession function not found")
snapshot = main.find("editSessionSnapshot = projectSnapshot()", fn, fn + 1600)
if snapshot < 0:
    raise SystemExit("beginEditingSession snapshot statement not found")
prefix = main[fn:snapshot]
if "sourceFormat = \"Temporary\"" not in prefix:
    inject = """if (active !in layers.indices) active = layers.lastIndex
        layers.forEach { layer ->
            if (layer.sourcePath.isBlank() && layer.sourceFormat.isBlank()) layer.sourceFormat = \"Temporary\"
        }
        """
    main = main[:snapshot] + inject + main[snapshot:]

# Add build identity in About. Kotlin string literals use single escaped
# newline sequences, not literal backslash-n text.
about_anchor = 'Triple("ⓘ", "About aGIS") { message("aGIS • A mobile GIS workspace for viewing, managing, analysing and exporting spatial data.") }'
about_replacement = r'''Triple("ⓘ", "About aGIS") { val packageInfo = packageManager.getPackageInfo(packageName, 0); /* BuildConfig.VERSION_CODE is not generated in this module. */ message("aGIS • Mobile GIS workspace\\nVersion: ${packageInfo.versionName ?: \"unknown\"}\\nBuild: ${packageInfo.versionCode}\\nPackage: $packageName\\n\\nViewing, managing, analysing and exporting spatial data.") }'''
if about_anchor in main:
    main = main.replace(about_anchor, about_replacement, 1)
elif "packageManager.getPackageInfo(packageName, 0)" not in main:
    raise SystemExit("About aGIS menu anchor not found")

mp.write_text(main, encoding="utf-8")
gp.write_text(gradle, encoding="utf-8")
gp.write_text(gradle, encoding="utf-8")

# Add original, hand-drawn GIS glyphs (not proprietary ArcGIS artwork).
glyph = root / "app/src/main/java/com/agis/app/RibbonGlyphDrawable.kt"
if glyph.is_file():
    g = glyph.read_text(encoding="utf-8")
    marker = '            else -> { circle(c,24f,24f,16f);line(c,24f,13f,24f,35f);line(c,13f,24f,35f,24f) }'
    extra = r'''            "Add Data","Open" -> { c.drawRoundRect(RectF(7f,12f,41f,39f),3f,3f,paint);line(c,7f,19f,20f,19f,24f,24f,41f,24f);line(c,24f,6f,24f,22f);line(c,17f,15f,24f,22f,31f,15f) }
            "Save" -> { c.drawRoundRect(RectF(8f,7f,40f,41f),3f,3f,paint);c.drawRect(14f,7f,34f,19f,paint);c.drawRect(14f,27f,34f,41f,paint);line(c,17f,32f,31f,32f) }
            "Zoom In" -> { circle(c,20f,20f,13f);line(c,29f,29f,42f,42f);line(c,20f,13f,20f,27f);line(c,13f,20f,27f,20f) }
            "Zoom Out" -> { circle(c,20f,20f,13f);line(c,29f,29f,42f,42f);line(c,13f,20f,27f,20f) }
            "Pan" -> { line(c,24f,5f,24f,43f);line(c,5f,24f,43f,24f);line(c,18f,12f,24f,5f,30f,12f);line(c,18f,36f,24f,43f,30f,36f);line(c,12f,18f,5f,24f,12f,30f);line(c,36f,18f,43f,24f,36f,30f) }
            "Identify" -> { circle(c,21f,20f,14f);line(c,31f,30f,42f,41f);line(c,21f,12f,21f,22f);circle(c,21f,29f,1.5f,true) }
            "Buffer" -> { c.drawOval(RectF(5f,5f,43f,43f),paint);c.drawOval(RectF(13f,13f,35f,35f),paint);circle(c,24f,24f,3f,true) }
            "Clip","Erase" -> { line(c,6f,12f,24f,6f,42f,12f,42f,36f,24f,42f,6f,36f,6f,12f);line(c,24f,6f,24f,42f) }
            "Intersect","Union","Dissolve" -> { c.drawOval(RectF(4f,10f,28f,36f),paint);c.drawOval(RectF(20f,10f,44f,36f),paint);circle(c,24f,23f,3f,true) }
            "Raster Calculator","NDVI","Reclassify" -> { c.drawRect(7f,7f,41f,41f,paint);for(i in 1..3){line(c,7f,7f+i*8f,41f,7f+i*8f);line(c,7f+i*8f,7f,7f+i*8f,41f)};line(c,10f,34f,18f,26f,25f,30f,37f,14f) }
            "Slope","Hillshade" -> { line(c,6f,39f,42f,39f);line(c,8f,36f,25f,8f,40f,36f);line(c,25f,8f,25f,39f) }
            "Symbology" -> { circle(c,15f,15f,6f,true);circle(c,33f,15f,6f);circle(c,15f,33f,6f);circle(c,33f,33f,6f,true) }
            "Labels","Select By Attributes" -> { c.drawRoundRect(RectF(6f,8f,42f,40f),4f,4f,paint);line(c,12f,17f,36f,17f);line(c,12f,24f,31f,24f);line(c,12f,31f,26f,31f) }
            "Layout","Export Map","Print" -> { c.drawRect(7f,7f,41f,41f,paint);c.drawRect(13f,13f,35f,29f,paint);line(c,13f,34f,35f,34f);line(c,13f,38f,28f,38f) }
            "Basemap","Imagery" -> { c.drawCircle(24f,24f,17f,paint);line(c,7f,24f,41f,24f);c.drawOval(RectF(15f,7f,33f,41f),paint);line(c,10f,15f,38f,15f);line(c,10f,33f,38f,33f) }
            "Coordinate System" -> { circle(c,24f,24f,17f);line(c,7f,24f,41f,24f);line(c,24f,7f,24f,41f);c.drawOval(RectF(15f,7f,33f,41f),paint) }
            "Contents","Catalog","Geoprocessing","Table" -> { c.drawRoundRect(RectF(7f,7f,41f,41f),3f,3f,paint);line(c,7f,18f,41f,18f);line(c,7f,29f,41f,29f);line(c,19f,7f,19f,41f) }
            "Download" -> { line(c,24f,5f,24f,29f);line(c,14f,20f,24f,30f,34f,20f);line(c,7f,35f,7f,42f,41f,42f,41f,35f) }
'''
    g = replace_once(g, marker, extra + marker, "ribbon glyph expansion")
    glyph.write_text(g, encoding="utf-8")

print("MPK/MPKX ZIP+7z importer and extended ArcGIS-inspired glyphs applied.")

about_anchor = 'Triple("ⓘ", "About aGIS") { message("aGIS • A mobile GIS workspace for viewing, managing, analysing and exporting spatial data.") }'
about_replacement = 'Triple("ⓘ", "About aGIS") { message("aGIS • A mobile GIS workspace\\\\nVersion: ${BuildConfig.VERSION_NAME}\\\\nBuild: ${BuildConfig.VERSION_CODE}\\\\nPackage: ${BuildConfig.APPLICATION_ID}\\\\n\\\\nA mobile GIS workspace for viewing, managing, analysing and exporting spatial data.") }'
if about_anchor in main:
    main = main.replace(about_anchor, about_replacement, 1)
elif "BuildConfig.VERSION_CODE" not in main:
    raise SystemExit("About aGIS menu anchor not found")
