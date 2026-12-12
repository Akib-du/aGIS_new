from pathlib import Path
import re

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
src = MAIN.read_text(encoding="utf-8")

# 1) Add a genuinely separate KMZ To Layer entry to the Analysis toolbox.
menu_start = src.find('private fun analysisMenu()')
menu_end = src.find('\n    private fun createLayer', menu_start)
if menu_start < 0 or menu_end < 0:
    raise SystemExit("Could not locate Analysis toolbox menu.")
menu = src[menu_start:menu_end]
if '"KMZ to Layer"' not in menu:
    old_labels = '"KML to Layer", "Reprojection"'
    new_labels = '"KML to Layer", "KMZ to Layer", "Reprojection"'
    if old_labels not in menu:
        raise SystemExit("Could not find KML/Reprojection labels in Analysis toolbox.")
    menu = menu.replace(old_labels, new_labels, 1)

    old_actions = '7 -> layerToKmlTool(); 8 -> kmlToLayerTool(); 9 -> reproject()'
    new_actions = '7 -> layerToKmlTool(); 8 -> kmlToLayerTool(); 9 -> kmzToLayerTool(); 10 -> reproject()'
    if old_actions not in menu:
        raise SystemExit("Could not find Analysis toolbox action indices.")
    menu = menu.replace(old_actions, new_actions, 1)
    src = src[:menu_start] + menu + src[menu_end:]

if "private fun kmzToLayerTool()" not in src:
    anchor = "    private fun importKmlKmzUri(uri: Uri) {"
    if anchor not in src:
        raise SystemExit("Could not locate the shared KML/KMZ import handler.")
    alias = '''    private fun kmzToLayerTool() {
        // Separate toolbox entry; uses the same hardened KMZ/KML archive pipeline.
        kmlToLayerTool()
    }

'''
    src = src.replace(anchor, alias + anchor, 1)

# 2) Fix the actual Edit ribbon conversion path. The earlier patch changed a
# different Analysis branch; this function was still polygonizing each feature
# independently, which loses rings composed of several line features.
fn_start = src.find("    private fun convertEditLayerGeometry(operation: String) {")
fn_end = src.find("    private fun extractLineParts", fn_start)
if fn_start < 0 or fn_end < 0:
    raise SystemExit("Could not locate convertEditLayerGeometry() block.")
fn = src[fn_start:fn_end]

old_case = '''                "LineToPolygon" -> {
                    require(layer.geometryType in listOf("LineString", "MultiLineString")) {
                        "Line to Polygon requires a LineString or MultiLineString layer."
                    }
                    layer.features.map { feature ->
                        val polygonizer = Polygonizer()
                        polygonizer.add(feature.geometry)
                        val polygons = polygonizer.polygons.filterIsInstance<org.locationtech.jts.geom.Polygon>()
                            .filter { it.isValid && it.area > 0.0 }
                        require(polygons.isNotEmpty()) {
                            "Line feature " + feature.id + " does not form a closed polygon ring. Close each line and try again."
                        }
                        GisFeature(id = feature.id,
                            geometry = factory.createMultiPolygon(polygons.toTypedArray()),
                            attributes = LinkedHashMap(feature.attributes))
                    }
                }'''
new_case = '''                "LineToPolygon" -> {
                    require(layer.geometryType in listOf("LineString", "MultiLineString")) {
                        "Line to Polygon requires a LineString or MultiLineString layer."
                    }
                    val sourceFeatures = layer.features.toList()
                    require(sourceFeatures.isNotEmpty()) { "The line layer contains no features." }

                    // Node all line features together before polygonizing. Closed
                    // boundaries may be assembled from multiple separate features.
                    val nodedNetwork = UnaryUnionOp.union(sourceFeatures.map { it.geometry })
                    val polygonizer = Polygonizer()
                    polygonizer.add(nodedNetwork)
                    val polygons = polygonizer.polygons
                        .filterIsInstance<org.locationtech.jts.geom.Polygon>()
                        .filter { it.isValid && it.area > 0.0 }
                        .distinctBy { it.norm().toText() }

                    require(polygons.isNotEmpty()) {
                        "No closed polygons were found in the complete line network. Check for gaps, overlaps, or unclosed boundaries."
                    }

                    val spatialIndex = org.locationtech.jts.index.strtree.STRtree()
                    sourceFeatures.forEach { feature ->
                        spatialIndex.insert(feature.geometry.envelopeInternal, feature)
                    }

                    polygons.map { polygon ->
                        val candidates = spatialIndex.query(polygon.boundary.envelopeInternal)
                            .filterIsInstance<GisFeature>()
                        val sourceFeature = candidates.maxByOrNull { candidate ->
                            runCatching { candidate.geometry.intersection(polygon.boundary).length }
                                .getOrDefault(0.0)
                        } ?: sourceFeatures.first()
                        GisFeature(
                            id = UUID.randomUUID().toString(),
                            geometry = factory.createMultiPolygon(arrayOf(polygon)),
                            attributes = LinkedHashMap(sourceFeature.attributes)
                        )
                    }
                }'''
if old_case in fn:
    fn = fn.replace(old_case, new_case, 1)
elif "Node all line features together before polygonizing." not in fn:
    raise SystemExit("Could not match the old per-feature Line To Polygon implementation.")
src = src[:fn_start] + fn + src[fn_end:]

# 3) Re-enable map gestures whenever the map is rendered, not only once when
# the edit session starts (the map may not yet have been ready at that moment).
render_anchor = "    private fun render() {\n        val style = map?.style ?: return"
render_replacement = '''    private fun render() {
        runCatching { map?.uiSettings?.isZoomGesturesEnabled = true }
        runCatching { map?.uiSettings?.isRotateGesturesEnabled = true }
        runCatching { map?.uiSettings?.isScrollGesturesEnabled = true }
        val style = map?.style ?: return'''
if render_anchor in src:
    src = src.replace(render_anchor, render_replacement, 1)
elif "map?.uiSettings?.isScrollGesturesEnabled = true" not in src:
    raise SystemExit("Could not locate render() for persistent edit-mode gesture enabling.")

assert '"KMZ to Layer"' in src
assert '9 -> kmzToLayerTool(); 10 -> reproject()' in src
assert "private fun kmzToLayerTool()" in src
assert "Node all line features together before polygonizing." in src
assert "UnaryUnionOp.union(sourceFeatures.map { it.geometry })" in src
assert "map?.uiSettings?.isZoomGesturesEnabled = true" in src
assert "map?.uiSettings?.isScrollGesturesEnabled = true" in src

MAIN.write_text(src, encoding="utf-8")
print("Added separate KMZ To Layer tool; fixed network-wide Line To Polygon; persistently enabled edit map gestures.")
