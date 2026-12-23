from pathlib import Path
import re

VECTOR = Path("agis14/app/src/main/java/com/agis/app/VectorAnalysis.kt")
EXPORT_PATCH = Path("feature-patches/fix-ogr-geometrycollection-export.py")
GRASS_PATCH = Path("feature-patches/add-grass-processing.py")
BACKEND = Path("feature-patches/grass_backend.py")
MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")

def replace_function(src, signature, replacement):
    start = src.find(signature)
    if start < 0:
        raise SystemExit("Missing Kotlin function: " + signature)
    brace = src.find("{", start)
    if brace < 0:
        raise SystemExit("Missing function body: " + signature)
    depth = 0
    in_string = False
    triple = False
    escaped = False
    i = brace
    while i < len(src):
        if src.startswith('"""', i) and not in_string:
            triple = not triple
            i += 3
            continue
        ch = src[i]
        if not triple:
            if ch == '"' and not escaped:
                in_string = not in_string
            if not in_string:
                if ch == "{": depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        return src[:start] + replacement.rstrip() + src[i+1:]
            escaped = (ch == "\\" and not escaped)
            if ch != "\\": escaped = False
        i += 1
    raise SystemExit("Unclosed Kotlin function: " + signature)

src = VECTOR.read_text(encoding="utf-8")

helpers = r'''    // Build-time hardening: remove non-finite XY coordinates before any topology
    // operation. Android/JTS overlay must never receive NaN or +/-Infinity.
    private fun sanitizeOverlayGeometry(geometry: Geometry): Geometry? {
        val factory = geometry.factory
        fun cleanCoordinates(line: LineString): Array<Coordinate> {
            val result = mutableListOf<Coordinate>()
            for (coordinate in line.coordinates) {
                if (!coordinate.x.isFinite() || !coordinate.y.isFinite()) continue
                if (result.isEmpty() || result.last().x != coordinate.x || result.last().y != coordinate.y) {
                    result.add(Coordinate(coordinate.x, coordinate.y))
                }
            }
            return result.toTypedArray()
        }
        fun cleanRing(line: LineString): LinearRing? {
            val points = cleanCoordinates(line).toMutableList()
            if (points.size < 3) return null
            if (points.first().x != points.last().x || points.first().y != points.last().y) {
                points.add(Coordinate(points.first()))
            }
            if (points.size < 4) return null
            return runCatching { factory.createLinearRing(points.toTypedArray()) }.getOrNull()
        }
        return when (geometry) {
            is Polygon -> {
                val shell = cleanRing(geometry.exteriorRing) ?: return null
                val holes = (0 until geometry.numInteriorRing).mapNotNull { cleanRing(geometry.getInteriorRingN(it)) }
                val polygon = runCatching { factory.createPolygon(shell, holes.toTypedArray()) }.getOrNull() ?: return null
                runCatching { if (polygon.isValid) polygon else polygon.buffer(0.0) }.getOrNull()
                    ?.takeUnless { it.isEmpty }
            }
            is LineString -> {
                val coordinates = cleanCoordinates(geometry)
                if (coordinates.size < 2) null
                else runCatching { factory.createLineString(coordinates) }.getOrNull()
            }
            is Point -> {
                val coordinate = geometry.coordinate ?: return null
                if (!coordinate.x.isFinite() || !coordinate.y.isFinite()) null
                else factory.createPoint(Coordinate(coordinate.x, coordinate.y))
            }
            is GeometryCollection -> {
                val parts = (0 until geometry.numGeometries).mapNotNull {
                    sanitizeOverlayGeometry(geometry.getGeometryN(it))
                }
                if (parts.isEmpty()) null else factory.createGeometryCollection(parts.toTypedArray())
            }
            else -> null
        }
    }

    private fun robustOverlay(left: Geometry, right: Geometry, operation: Int): Geometry {
        return org.locationtech.jts.operation.overlayng.OverlayNGRobust.overlay(
            left, right, operation
        )
    }

    private fun robustUnion(geometries: Collection<Geometry>): Geometry {
        val valid = geometries.mapNotNull { sanitizeOverlayGeometry(it) }
        require(valid.isNotEmpty()) { "No valid finite geometries remain for overlay." }
        var result = valid.first()
        for (next in valid.drop(1)) {
            result = robustOverlay(result, next, org.locationtech.jts.operation.overlayng.OverlayNG.UNION)
        }
        return result
    }

'''
# Insert helper block once, replacing previous versions if the patch is replayed.
marker = "    private fun safeIntersection("
if "private fun sanitizeOverlayGeometry(" not in src:
    if src.count(marker) != 1:
        raise SystemExit("Cannot find safeIntersection insertion point")
    src = src.replace(marker, helpers + marker, 1)

safe_intersection = r'''    private fun safeIntersection(left: Geometry, right: Geometry, outputDimension: Int): Geometry? {
        val cleanLeft = sanitizeOverlayGeometry(left) ?: return null
        val cleanRight = sanitizeOverlayGeometry(right) ?: return null
        val leftDimension = leafGeometries(cleanLeft).maxOfOrNull { it.dimension } ?: return null
        val rightDimension = leafGeometries(cleanRight).maxOfOrNull { it.dimension } ?: return null
        val a = geometryForDimension(cleanLeft, leftDimension) ?: return null
        val b = geometryForDimension(cleanRight, rightDimension) ?: return null
        val result = robustOverlay(a, b, org.locationtech.jts.operation.overlayng.OverlayNG.INTERSECTION)
        if (result.isEmpty) return null
        return geometryForDimension(result, outputDimension)
    }'''
src = replace_function(src, "    private fun safeIntersection(", safe_intersection)

safe_difference = r'''    private fun safeDifference(input: Geometry, mask: Geometry, outputDimension: Int): Geometry? {
        val cleanInput = sanitizeOverlayGeometry(input) ?: return null
        val cleanMask = sanitizeOverlayGeometry(mask) ?: return null
        val inputDimension = leafGeometries(cleanInput).maxOfOrNull { it.dimension } ?: return null
        val maskDimension = leafGeometries(cleanMask).maxOfOrNull { it.dimension } ?: return null
        val a = geometryForDimension(cleanInput, inputDimension) ?: return null
        val b = geometryForDimension(cleanMask, maskDimension) ?: return null
        val result = robustOverlay(a, b, org.locationtech.jts.operation.overlayng.OverlayNG.DIFFERENCE)
        if (result.isEmpty) return null
        return geometryForDimension(result, outputDimension)
    }'''
src = replace_function(src, "    private fun safeDifference(", safe_difference)

# Replace all remaining unary unions in this file with the robust finite-coordinate path.
src = src.replace("UnaryUnionOp.union(", "robustUnion(")
if "UnaryUnionOp.union(" in src:
    raise SystemExit("Unhardened UnaryUnionOp call remains in VectorAnalysis.kt")

for token in ("sanitizeOverlayGeometry(", "OverlayNGRobust.overlay(", "OverlayNG.INTERSECTION",
              "OverlayNG.DIFFERENCE", "OverlayNG.UNION", "robustUnion("):
    if token not in src:
        raise SystemExit("Robust overlay validation failed: " + token)
VECTOR.write_text(src, encoding="utf-8")

# The dedicated OGR patch now owns the complete finite-coordinate preflight.
export_src = EXPORT_PATCH.read_text(encoding="utf-8")
if "allow_nan=False" not in export_src or "_finite_position" not in export_src:
    raise SystemExit("OGR finite-coordinate export preflight is incomplete.")

# Remove GRASS branding and consolidate exact duplicate standard tools. Existing
# Spatial Analyst entries Fill/Flow Direction/Flow Accumulation/Watershed and
# Focal Statistics will dispatch to the native implementation rather than appear twice.
grass_src = GRASS_PATCH.read_text(encoding="utf-8")
grass_src = grass_src.replace('"Hydrology (GRASS)"', '"Hydrology"')
grass_src = grass_src.replace('"Terrain (GRASS)"', '"Terrain"')
grass_src = grass_src.replace('"Raster Analysis (GRASS)"', '"Raster Analysis"')
grass_src = grass_src.replace("GRASS • ", "")
grass_src = grass_src.replace('if "Fill" not in main_text:', 'if "Stream Extraction" not in main_text:')
grass_src = grass_src.replace("if '\"Fill\" ->' not in main_text:", "if '\"Stream Extraction\" ->' not in main_text:")
grass_src = grass_src.replace('"Fill Sinks (D8)"', '"Fill"')
grass_src = grass_src.replace('"Flow Direction (D8)"', '"Flow Direction"')
grass_src = grass_src.replace('"Flow Accumulation (MFD)"', '"Flow Accumulation"')
grass_src = grass_src.replace('"Watershed Basins"', '"Watershed"')
grass_src = grass_src.replace('            "Focal Statistics" -> "method=average; size=3"\\n', "")
grass_src = grass_src.replace('    ("Hydrology", "Fill", "Fill DEM artifacts; do not automatically remove genuine wetland depressions."),\n', "")
grass_src = grass_src.replace('    ("Hydrology", "Flow Direction", "Create D8 flow directions encoded as AGNPS clockwise codes 1–8."),\n', "")
grass_src = grass_src.replace('    ("Hydrology", "Flow Accumulation", "Calculate multiple-flow-direction contributing area with GRASS r.watershed."),\n', "")
grass_src = grass_src.replace('    ("Hydrology", "Watershed", "Delineate exterior catchment basins using the GRASS MFD watershed algorithm."),\n', "")
# Keep one Focal Statistics item: the standard catalog entry is the consolidated one.
grass_src = grass_src.replace('    ("Raster Analysis", "Focal Statistics", "Run GRASS neighbourhood statistics: average, median, min, max, range, sum or standard deviation."),\n', '')
grass_src = grass_src.replace('toolName.startsWith("GRASS •")', 'toolName in grassRasterTools')
grass_src = grass_src.replace('if (toolName.startsWith("GRASS •")) {', 'if (toolName in grassRasterTools) {')
grass_src = grass_src.replace('"GRASS GIS 8.6 native ARM64 engine. Outputs preserve the input CRS. Fill sinks only when they are DEM artifacts; genuine wetlands/depressions may be meaningful."', '"Native hydrology and terrain engine. Outputs preserve the input CRS. Fill sinks only when they are DEM artifacts; genuine wetland depressions may be meaningful."')
# Replace help keys after removing GRASS prefix.
grass_src = grass_src.replace('"Fill Sinks (D8)" ->', '"Fill" ->')
grass_src = grass_src.replace('"Flow Direction (D8)" ->', '"Flow Direction" ->')
grass_src = grass_src.replace('"Flow Accumulation (MFD)" ->', '"Flow Accumulation" ->')
grass_src = grass_src.replace('"Watershed Basins" ->', '"Watershed" ->')
# Dispatch aliases expected by the Python backend.
GRASS_PATCH.write_text(grass_src, encoding="utf-8")

# The build already applied the integration script, so update its generated UI too.
main_text = MAIN.read_text(encoding="utf-8")
# Normalize engine conditions before stripping the visible GRASS label.
main_text = main_text.replace('toolName.startsWith("GRASS •")', "toolName in grassRasterTools")
main_text = main_text.replace('toolName.startsWith("")', "toolName in grassRasterTools")
main_text = main_text.replace("GRASS • ", "")
main_text = main_text.replace("GRASS GIS 8.6", "Native processing")
main_text = main_text.replace("GRASS", "native")
main_text = "\n".join(line for line in main_text.splitlines() if '"Focal Statistics" -> "method=average; size=3"' not in line) + "\n"
main_text = main_text.replace('"Hydrology (native)"', '"Hydrology"')
main_text = main_text.replace('"Terrain (native)"', '"Terrain"')
main_text = main_text.replace('"Raster Analysis (native)"', '"Raster Analysis"')

# Rewrite the actual native engine dispatch based on the call site, avoiding
# fragile string matching on the branded tool names.
if "val grassRasterTools" not in main_text:
    raise SystemExit("Native raster tool set is missing.")
grass_call = "PythonEngine.grassTool("
call_pos = main_text.find(grass_call)
if call_pos < 0:
    raise SystemExit("Native raster engine call is missing.")
before_call = main_text[:call_pos]
condition_start = before_call.rfind("if (")
condition_end = before_call.find(") {", condition_start)
if condition_start < 0 or condition_end < 0:
    raise SystemExit("Could not locate native raster execution dispatch.")
if before_call[condition_end + 3:].strip():
    raise SystemExit("Native raster execution dispatch is not adjacent to its engine call.")
main_text = (
    main_text[:condition_start]
    + "if (toolName in grassRasterTools) {"
    + main_text[condition_end + 3:]
)
if "if (toolName in grassRasterTools) {" not in main_text:
    raise SystemExit("Native raster-tool dispatch was not generated.")
if 'toolName.startsWith("")' in main_text:
    raise SystemExit("Empty-prefix dispatch would route unrelated tools to the native raster engine.")
duplicate_names = {"Fill", "Flow Direction", "Flow Accumulation", "Watershed", "Focal Statistics"}
filtered_lines = []
for line in main_text.splitlines():
    if any(f'Triple("Hydrology", "{name}",' in line for name in duplicate_names):
        continue
    if 'Triple("Raster Analysis", "Focal Statistics",' in line:
        continue
    filtered_lines.append(line)
main_text = "\n".join(filtered_lines) + "\n"
for tool in ("Fill", "Flow Direction", "Flow Accumulation", "Watershed"):
    main_text = main_text.replace(
        f'Triple("Spatial Analyst", "{tool}",',
        f'Triple("Hydrology", "{tool}",'
    )
main_text = main_text.replace(
    'Triple("Spatial Analyst", "Focal Statistics",',
    'Triple("Raster Analysis", "Focal Statistics",'
)
MAIN.write_text(main_text, encoding="utf-8")

backend_src = BACKEND.read_text(encoding="utf-8")
backend_src = backend_src.replace('key = str(tool).strip()', '''key = str(tool).strip()
    aliases = {
        "Fill": "Fill Sinks (D8)",
        "Flow Direction": "Flow Direction (D8)",
        "Flow Accumulation": "Flow Accumulation (MFD)",
        "Watershed": "Watershed Basins",
        "Focal Statistics": "Focal Statistics",
    }
    key = aliases.get(key, key)
    key = "GRASS • " + key''')
BACKEND.write_text(backend_src, encoding="utf-8")
generated_backend = Path("agis14/app/src/main/python/grass_backend.py")
if generated_backend.is_file():
    generated_backend.write_text(backend_src, encoding="utf-8")

print("Hardened JTS overlays, OGR export preflight, and consolidated tool labels.")
