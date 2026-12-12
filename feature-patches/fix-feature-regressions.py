from pathlib import Path
import re

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
RUNTIME = Path("agis14/app/src/main/python/agis_runtime.py")
src = MAIN.read_text(encoding="utf-8")

# ---------------------------------------------------------------------------
# Feature To Polygon: node the complete line network before polygonizing it.
# The previous implementation polygonized each source feature independently,
# so boundaries distributed over thousands of line features were lost.
# ---------------------------------------------------------------------------
old = '''                "LineToPolygon" -> {
                    require(layer.geometryType in listOf("LineString", "MultiLineString")) {
                        "Line to Polygon requires a LineString or MultiLineString layer."
                    }
                    layer.features.map { feature ->
                        val polygonizer = Polygonizer()
                        polygonizer.add(feature.geometry)
                        val polygons = polygonizer.polygons.filterIsInstance<org.locationtech.jts.geom.Polygon>()
                            .filter { it.isValid && it.area > 0.0 }
                        require(polygons.isNotEmpty()) {
                            "Line feature " + feature.id + " does not form a closed polygon ring."
                        }
                        GisFeature(id = feature.id,
                            geometry = factory.createMultiPolygon(polygons.toTypedArray()),
                            attributes = LinkedHashMap(feature.attributes))
                    }
                }'''
new = '''                "LineToPolygon" -> {
                    require(layer.geometryType in listOf("LineString", "MultiLineString")) {
                        "Line to Polygon requires a LineString or MultiLineString layer."
                    }
                    // A parcel boundary is commonly split across many source records.
                    // Unary union nodes intersections and joins coincident linework
                    // before Polygonizer sees the complete planar network.
                    val sourceFeatures = layer.features.toList()
                    val nodedNetwork = UnaryUnionOp.union(sourceFeatures.map { it.geometry })
                    val polygonizer = Polygonizer()
                    polygonizer.add(nodedNetwork)
                    val polygons = polygonizer.polygons
                        .filterIsInstance<org.locationtech.jts.geom.Polygon>()
                        .filter { it.isValid && it.area > 0.0 }
                        .distinctBy { it.toText() }
                    require(polygons.isNotEmpty()) {
                        "No closed areas were found. Check for gaps or disconnected boundary lines."
                    }
                    val spatialIndex = org.locationtech.jts.index.strtree.STRtree()
                    sourceFeatures.forEach { spatialIndex.insert(it.geometry.envelopeInternal, it) }
                    polygons.map { polygon ->
                        val nearby = spatialIndex.query(polygon.boundary.envelopeInternal)
                            .filterIsInstance<GisFeature>()
                        val sourceFeature = nearby.firstOrNull {
                            runCatching { it.geometry.intersects(polygon.boundary) }.getOrDefault(false)
                        } ?: sourceFeatures.first()
                        GisFeature(
                            id = UUID.randomUUID().toString(),
                            geometry = polygon,
                            attributes = LinkedHashMap(sourceFeature.attributes)
                        )
                    }
                }'''
if old not in src:
    raise SystemExit("Could not locate the per-feature LineToPolygon implementation.")
src = src.replace(old, new, 1)

# ---------------------------------------------------------------------------
# Cut geometry repair before it reaches GeoJSON / OGR save.
# ---------------------------------------------------------------------------
old = '''            val pieces = candidates.flatMap { extractPolygonParts(original.intersection(it)) }
                .filter { it.area > 1e-15 }.distinctBy { it.toText() }'''
new = '''            val pieces = candidates.flatMap { candidate ->
                val intersection = original.intersection(candidate)
                val repaired = if (intersection.isValid) intersection else intersection.buffer(0)
                extractPolygonParts(repaired)
            }.flatMap { piece ->
                val repaired = if (piece.isValid) piece else piece.buffer(0)
                extractPolygonParts(repaired)
            }.filter { it.isValid && it.area > 1e-15 }.distinctBy { it.toText() }'''
if old not in src:
    raise SystemExit("Could not locate Cut Polygon piece-generation block.")
src = src.replace(old, new, 1)

# ---------------------------------------------------------------------------
# KML/KMZ: replace regex parsing with namespace-aware XML parsing. This emits
# separate Point, Line and Polygon layers; supports MultiGeometry, polygon
# outer/inner rings, ExtendedData, and large KML documents.
# ---------------------------------------------------------------------------
start = src.find("    private fun parseKml(source: String, name: String): GisLayer {")
end = src.find("    private fun importVectorFromDirectory", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate parseKml() boundaries.")

parser = r'''    private fun parseKmlLayers(source: String, name: String): List<GisLayer> {
        val factory = GeometryFactory()
        val parsed = mutableListOf<Pair<String, GisFeature>>()
        val documentFactory = javax.xml.parsers.DocumentBuilderFactory.newInstance().apply {
            isNamespaceAware = true
            isExpandEntityReferences = false
            runCatching { setFeature("http://apache.org/xml/features/disallow-doctype-decl", true) }
            runCatching { setFeature("http://xml.org/sax/features/external-general-entities", false) }
            runCatching { setFeature("http://xml.org/sax/features/external-parameter-entities", false) }
            runCatching { setAttribute(javax.xml.XMLConstants.ACCESS_EXTERNAL_DTD, "") }
            runCatching { setAttribute(javax.xml.XMLConstants.ACCESS_EXTERNAL_SCHEMA, "") }
        }
        val document = documentFactory.newDocumentBuilder().parse(
            org.xml.sax.InputSource(java.io.StringReader(source))
        )
        document.documentElement.normalize()

        fun local(element: org.w3c.dom.Element): String {
            return (element.localName ?: element.tagName.substringAfter(':')).lowercase(Locale.ROOT)
        }

        fun children(element: org.w3c.dom.Element): List<org.w3c.dom.Element> {
            val result = mutableListOf<org.w3c.dom.Element>()
            val nodes = element.childNodes
            for (index in 0 until nodes.length) {
                val node = nodes.item(index)
                if (node is org.w3c.dom.Element) result.add(node)
            }
            return result
        }

        fun descendants(element: org.w3c.dom.Element): List<org.w3c.dom.Element> {
            val result = mutableListOf<org.w3c.dom.Element>()
            fun visit(parent: org.w3c.dom.Element) {
                for (child in children(parent)) {
                    result.add(child)
                    visit(child)
                }
            }
            visit(element)
            return result
        }

        fun parseCoordinateText(text: String): List<Coordinate> {
            return text.trim().split(Regex("\\s+")).mapNotNull { token ->
                val values = token.trim().split(',')
                if (values.size < 2) null
                else runCatching {
                    Coordinate(values[0].trim().toDouble(), values[1].trim().toDouble())
                }.getOrNull()
            }
        }

        fun coordinatesWithin(element: org.w3c.dom.Element): List<Coordinate> {
            val coordinateElements = descendants(element).filter { local(it) == "coordinates" }.toMutableList()
            if (local(element) == "coordinates") coordinateElements.add(0, element)
            return coordinateElements.flatMap { parseCoordinateText(it.textContent ?: "") }
        }

        fun makeRing(container: org.w3c.dom.Element): org.locationtech.jts.geom.LinearRing? {
            var coordinates = coordinatesWithin(container)
            if (coordinates.size < 3) return null
            if (coordinates.first() != coordinates.last()) coordinates = coordinates + coordinates.first()
            if (coordinates.size < 4) return null
            return runCatching { factory.createLinearRing(coordinates.toTypedArray()) }.getOrNull()
        }

        fun parseGeometry(element: org.w3c.dom.Element): List<Geometry> {
            return when (local(element)) {
                "point" -> {
                    val coordinates = coordinatesWithin(element)
                    if (coordinates.isEmpty()) emptyList()
                    else listOf(factory.createPoint(coordinates.first()))
                }
                "linestring" -> {
                    val coordinates = coordinatesWithin(element)
                    if (coordinates.size < 2) emptyList()
                    else listOf(factory.createLineString(coordinates.toTypedArray()))
                }
                "polygon" -> {
                    val outer = descendants(element).firstOrNull { local(it) == "outerboundaryis" }
                    val shell = makeRing(outer ?: element)
                    if (shell == null) emptyList()
                    else {
                        val holes = descendants(element)
                            .filter { local(it) == "innerboundaryis" }
                            .mapNotNull { makeRing(it) }
                        runCatching { listOf(factory.createPolygon(shell, holes.toTypedArray())) }
                            .getOrDefault(emptyList())
                    }
                }
                "multigeometry" -> children(element).flatMap { parseGeometry(it) }
                "track" -> {
                    val coordinates = descendants(element).filter { local(it) == "coord" }.mapNotNull { node ->
                        val values = (node.textContent ?: "").trim().split(Regex("\\s+"))
                        if (values.size < 2) null
                        else runCatching { Coordinate(values[0].toDouble(), values[1].toDouble()) }.getOrNull()
                    }
                    if (coordinates.size < 2) emptyList()
                    else listOf(factory.createLineString(coordinates.toTypedArray()))
                }
                else -> emptyList()
            }
        }

        val placemarks = descendants(document.documentElement).filter { local(it) == "placemark" }
        val geometryNames = setOf("point", "linestring", "polygon", "multigeometry", "track")
        for (placemark in placemarks) {
            val geometryNodes = children(placemark).filter { local(it) in geometryNames }
            val geometries = geometryNodes.flatMap { parseGeometry(it) }
            if (geometries.isEmpty()) continue

            val attributes = linkedMapOf<String, Any?>()
            val nameNode = descendants(placemark).firstOrNull { local(it) == "name" }
            val descriptionNode = descendants(placemark).firstOrNull { local(it) == "description" }
            nameNode?.textContent?.trim()?.takeIf { it.isNotEmpty() }?.let { attributes["Name"] = it }
            descriptionNode?.textContent?.trim()?.takeIf { it.isNotEmpty() }?.let { attributes["Description"] = it }

            for (dataNode in descendants(placemark).filter { local(it) == "data" || local(it) == "simpledata" }) {
                val fieldName = dataNode.getAttribute("name").trim()
                if (fieldName.isBlank()) continue
                val valueNode = descendants(dataNode).firstOrNull { local(it) == "value" }
                val value = (valueNode?.textContent ?: dataNode.textContent ?: "").trim()
                if (value.isNotEmpty()) attributes[fieldName] = value
            }

            for (geometry in geometries) {
                val family = when (geometry.dimension) {
                    0 -> "Point"
                    1 -> "Line"
                    2 -> "Polygon"
                    else -> continue
                }
                parsed.add(family to GisFeature(
                    id = UUID.randomUUID().toString(),
                    geometry = geometry,
                    attributes = LinkedHashMap(attributes)
                ))
            }
        }

        val orderedFamilies = listOf("Point", "Line", "Polygon")
        return orderedFamilies.mapNotNull { family ->
            val features = parsed.filter { it.first == family }.map { it.second }
            if (features.isEmpty()) null
            else {
                val suffix = when (family) {
                    "Point" -> "Points"
                    "Line" -> "Lines"
                    else -> "Polygons"
                }
                val layerName = if (orderedFamilies.count { key -> parsed.any { it.first == key } } > 1) {
                    name + " - " + suffix
                } else name
                GisLayer(
                    name = layerName,
                    geometryType = features.first().geometry.geometryType,
                    features = features
                )
            }
        }
    }

'''
src = src[:start] + parser + src[end:]

# Update the general Open Data KMZ/KML path to add all geometry-family layers.
old_open = "val layer = parseKml(kml.readText(Charsets.UTF_8), name.substringBeforeLast('.'))"
if old_open in src:
    src = src.replace(old_open,
        "val importedLayers = parseKmlLayers(kml.readText(Charsets.UTF_8), name.substringBeforeLast('.'))", 1)
    old_block = '''                                if (layer.features.isEmpty()) message("A KML file was found in $name, but no supported Point, LineString or Polygon features could be read.")
                                else addImportedVector(layer)'''
    new_block = '''                                if (importedLayers.isEmpty()) {
                                    message("A KML file was found in $name, but no supported Point, LineString or Polygon features could be read.")
                                } else {
                                    importedLayers.forEach { addImportedVector(it) }
                                    status.text = "Imported " + importedLayers.sumOf { it.features.size } + " KML features from " + name
                                }'''
    if old_block not in src:
        raise SystemExit("Could not locate the Open Data KML import result block.")
    src = src.replace(old_block, new_block, 1)

# Update the dedicated KML to Layer Toolbox pipeline.
old_tool = "val layer = parseKml(kmlFile.readText(Charsets.UTF_8), layerName)"
if old_tool in src:
    src = src.replace(old_tool,
        "val importedLayers = parseKmlLayers(kmlFile.readText(Charsets.UTF_8), layerName)", 1)
    old_check = '''                if (layer.features.isEmpty()) {
                    throw IllegalArgumentException("KML was opened, but no supported Point, LineString or Polygon features were found.")
                }
                runOnUiThread {
                    addImportedVector(layer)
                    status.text = "KML to Layer completed • " + layer.features.size + " features imported from " + display
                }'''
    new_check = '''                if (importedLayers.isEmpty()) {
                    throw IllegalArgumentException("KML was opened, but no supported Point, LineString or Polygon features were found.")
                }
                val importedCount = importedLayers.sumOf { it.features.size }
                runOnUiThread {
                    importedLayers.forEach { addImportedVector(it) }
                    status.text = "KML to Layer completed • " + importedCount + " features imported from " + display
                }'''
    if old_check not in src:
        raise SystemExit("Could not locate the Toolbox KML import result block.")
    src = src.replace(old_check, new_check, 1)

if "parseKml(" in src:
    raise SystemExit("A legacy parseKml() call remains; all KML paths must use parseKmlLayers().")

# ---------------------------------------------------------------------------
# Snapping: toggle on Edit ribbon and snap sketch vertices to nearby vertices
# or line/polygon edges in the currently loaded layers.
# ---------------------------------------------------------------------------
if "private var editSnappingEnabled = false" not in src:
    anchor = "    private var cutPolygonSketchActive = false\n"
    if anchor not in src:
        raise SystemExit("Could not locate edit state for snapping.")
    src = src.replace(anchor, anchor + "    private var editSnappingEnabled = false\n    private var editSnapTolerancePixels = 12.0\n", 1)

if 'Triple("⌁", if (editSnappingEnabled) "Snapping: On" else "Snapping: Off") { toggleEditSnapping() }' not in src:
    anchor = '                    Triple("✂", "Cut Polygon") { beginCutPolygon() },\n'
    if anchor not in src:
        raise SystemExit("Could not locate Edit ribbon Cut Polygon action.")
    src = src.replace(anchor,
        '                    Triple("⌁", if (editSnappingEnabled) "Snapping: On" else "Snapping: Off") { toggleEditSnapping() },\n' + anchor, 1)

# Wrap every sketch.add(argument) call while respecting nested parentheses.
def wrap_sketch_add_calls(text):
    needle = "sketch.add("
    positions = []
    cursor = 0
    while True:
        start_call = text.find(needle, cursor)
        if start_call < 0:
            break
        open_paren = start_call + len(needle) - 1
        depth = 0
        in_string = False
        escaped = False
        end_call = -1
        for index in range(open_paren, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == '(':
                depth += 1
            elif char == ')':
                depth -= 1
                if depth == 0:
                    end_call = index
                    break
        if end_call < 0:
            raise SystemExit("Could not parse a sketch.add() call.")
        argument = text[open_paren + 1:end_call]
        if not argument.lstrip().startswith("snapSketchPoint("):
            positions.append((start_call, end_call, argument))
        cursor = end_call + 1
    for start_call, end_call, argument in reversed(positions):
        text = text[:start_call] + "sketch.add(snapSketchPoint(" + argument + "))" + text[end_call + 1:]
    return text, len(positions)

src, wrapped_count = wrap_sketch_add_calls(src)
if wrapped_count < 1:
    raise SystemExit("Could not locate the sketch vertex insertion call for snapping.")

snap_methods = r'''    private fun toggleEditSnapping() {
        editSnappingEnabled = !editSnappingEnabled
        status.text = if (editSnappingEnabled) {
            "Snapping enabled • vertices and edges within " + editSnapTolerancePixels.toInt() + " screen pixels"
        } else {
            "Snapping disabled"
        }
        refresh()
    }

    private fun snapSketchPoint(point: LatLng): LatLng {
        if (!editSnappingEnabled || !editSessionActive || layers.isEmpty()) return point
        val zoom = runCatching { currentMap.cameraPosition.zoom.toDouble() }.getOrDefault(16.0)
        val cosine = kotlin.math.cos(Math.toRadians(point.latitude)).coerceAtLeast(0.01)
        val metersPerPixel = 156543.03392 * cosine / Math.pow(2.0, zoom)
        val toleranceMeters = editSnapTolerancePixels * metersPerPixel
        var bestDistance = toleranceMeters
        var bestPoint: LatLng? = null

        fun consider(localX: Double, localY: Double) {
            val distance = kotlin.math.hypot(localX, localY)
            if (distance < bestDistance) {
                bestDistance = distance
                bestPoint = LatLng(
                    point.latitude + localY / 110540.0,
                    point.longitude + localX / (111320.0 * cosine)
                )
            }
        }

        for (layer in layers) {
            for (feature in layer.features) {
                val coordinates = feature.geometry.coordinates
                for (coordinate in coordinates) {
                    val x = (coordinate.x - point.longitude) * 111320.0 * cosine
                    val y = (coordinate.y - point.latitude) * 110540.0
                    consider(x, y)
                }
                for (index in 0 until coordinates.size - 1) {
                    val first = coordinates[index]
                    val second = coordinates[index + 1]
                    val ax = (first.x - point.longitude) * 111320.0 * cosine
                    val ay = (first.y - point.latitude) * 110540.0
                    val bx = (second.x - point.longitude) * 111320.0 * cosine
                    val by = (second.y - point.latitude) * 110540.0
                    val dx = bx - ax
                    val dy = by - ay
                    val lengthSquared = dx * dx + dy * dy
                    if (lengthSquared <= 1e-12) continue
                    val fraction = (-(ax * dx + ay * dy) / lengthSquared).coerceIn(0.0, 1.0)
                    consider(ax + fraction * dx, ay + fraction * dy)
                }
            }
        }
        return bestPoint ?: point
    }

'''
if "private fun snapSketchPoint(point: LatLng)" not in src:
    anchor = "    private fun convertEditLayerGeometry(operation: String) {\n"
    if anchor not in src:
        raise SystemExit("Could not locate geometry edit methods for snapping helpers.")
    src = src.replace(anchor, snap_methods + anchor, 1)

# Pinch zoom is a native MapLibre gesture; explicitly keep it enabled when an
# edit session starts so drawing mode does not disable two-finger zoom.
old = "                editSessionActive = true\n                editTargetLayerId = layer.id"
if old not in src:
    old = "                editTargetLayerId = layer.id\n                editSessionSnapshot = projectSnapshot()\n                editSessionActive = true"
    new = "                editTargetLayerId = layer.id\n                editSessionSnapshot = projectSnapshot()\n                editSessionActive = true\n                runCatching { currentMap.uiSettings.isZoomGesturesEnabled = true }\n                runCatching { currentMap.uiSettings.isRotateGesturesEnabled = true }"
    if old not in src:
        raise SystemExit("Could not locate edit session start for pinch zoom.")
    src = src.replace(old, new, 1)
else:
    new = "                editSessionActive = true\n                runCatching { currentMap.uiSettings.isZoomGesturesEnabled = true }\n                runCatching { currentMap.uiSettings.isRotateGesturesEnabled = true }\n                editTargetLayerId = layer.id"
    src = src.replace(old, new, 1)

# ---------------------------------------------------------------------------
# Cut-save resilience: validate the serialized geometry before saving, catch
# background exceptions as Throwable, and route synchronous callback failures
# to an in-app error message instead of terminating the Activity.
# ---------------------------------------------------------------------------
encoded_old = "val encodedByLayer = sourceLayers.associateWith { layer -> GeoJson.encode(layer) }"
encoded_new = '''val encodedByLayer = sourceLayers.associateWith { layer ->
                    val invalidIndex = layer.features.indexOfFirst { feature -> !feature.geometry.isValid }
                    check(invalidIndex < 0) {
                        "Layer " + layer.name + " contains an invalid geometry at feature " + (invalidIndex + 1) + "."
                    }
                    runCatching { GeoJson.encode(layer) }.getOrElse { failure ->
                        throw IllegalStateException("Could not serialize edited layer " + layer.name + ".", failure)
                    }
                }'''
if encoded_old not in src:
    raise SystemExit("Could not locate the optimized save serialization block.")
src = src.replace(encoded_old, encoded_new, 1)

save_start = src.find("    private fun saveAndStopEditing() {")
if save_start < 0:
    raise SystemExit("Could not locate saveAndStopEditing().")
save_end = src.find("\n    private fun ", save_start + 10)
if save_end < 0:
    save_end = len(src)
save_block = src[save_start:save_end]
save_block, catches = re.subn(
    r"catch\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*Exception\s*\)",
    lambda match: "catch (" + match.group(1) + ": Throwable)",
    save_block
)
src = src[:save_start] + save_block + src[save_end:]

if "private fun safeSaveAndStopEditing()" not in src:
    wrapper = r'''    private fun safeSaveAndStopEditing() {
        try {
            saveAndStopEditing()
        } catch (failure: Throwable) {
            status.text = "Save failed • edits remain in the current session"
            val detail = failure.message ?: failure.javaClass.simpleName
            runOnUiThread {
                message("Could not save the edited layer. Your current edit session has not been stopped.\n\n" + detail)
            }
        }
    }

'''
    src = src[:save_start] + wrapper + src[save_start:]

# Redirect UI click handlers to the safe wrapper, but keep the original method declaration.
src = re.sub(r"(?<!fun )saveAndStopEditing\(\)", "safeSaveAndStopEditing()", src)

# Ensure the safe wrapper still calls the original implementation after the call-site rewrite.
src = src.replace(
    "private fun safeSaveAndStopEditing() {\n        try {\n            safeSaveAndStopEditing()",
    "private fun safeSaveAndStopEditing() {\n        try {\n            saveAndStopEditing()",
    1
)

MAIN.write_text(src, encoding="utf-8")
print("Applied network polygonization, XML KML/KMZ import, cut-save validation, pinch zoom and edit snapping.")
