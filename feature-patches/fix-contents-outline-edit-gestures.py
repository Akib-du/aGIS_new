from pathlib import Path
import re
import textwrap

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
CPP = Path("agis14/app/src/main/cpp/gdal_jni.cpp")
src = MAIN.read_text(encoding="utf-8")

def replace_once(source, old, new, label):
    count = source.count(old)
    if count != 1:
        raise SystemExit(label + ": expected one match, found " + str(count))
    return source.replace(old, new, 1)

# 1) Never consume MapLibre's touch stream while digitizing. Vertices are
# committed by OnMapClickListener; MapLibre must receive two-finger gestures.
start = src.find("    private fun handleMapDrawingTouch(event: MotionEvent): Boolean {")
end = src.find("    private fun renderSketchOverlay()", start)
if start < 0 or end < 0:
    raise SystemExit("Drawing touch handler boundaries not found")
touch = '''    private fun handleMapDrawingTouch(event: MotionEvent): Boolean {
        // Drawing vertices are added from the map click callback. Consuming
        // ACTION_DOWN/MOVE/UP here disables MapLibre pinch/rotate/pan gestures.
        // MapLibre must receive the complete stream to recognize pinch, rotate and pan, including Cut Polygon
        // (which uses the Line sketch mode).
        val drawing = mode in setOf("Point", "MultiPoint", "Line", "Polygon")
        if (drawing) {
            runCatching { map?.uiSettings?.isZoomGesturesEnabled = true }
            runCatching { map?.uiSettings?.isRotateGesturesEnabled = true }
            runCatching { map?.uiSettings?.isScrollGesturesEnabled = true }
        }
        return false
    }

'''
src = src[:start] + touch + src[end:]

# 2) The LineLayer sits above FillLayer and was repainting polygon edges with
# lineColor, hiding fillOutlineColor. Render polygon edges with outlineColor.
old = "        val lineColorExpression = vectorColorExpression(layer, sym.lineColor)"
new = '''        val isPolygonLayer = layer.geometryType.contains("polygon", ignoreCase = true) ||
            layer.features.any { it.geometry is org.locationtech.jts.geom.Polygon ||
                it.geometry is org.locationtech.jts.geom.MultiPolygon }
        val lineColorExpression = if (isPolygonLayer) Expression.color(Color.parseColor(sym.outlineColor))
            else vectorColorExpression(layer, sym.lineColor)'''
src = replace_once(src, old, new, "Polygon outline renderer")

# 3) Insert a geometry-aware vector legend below every vector Contents row.
refresh_start = src.find("    private fun refresh() {")
refresh_end = src.find("\n    private fun rasterLegendView(", refresh_start + 1)
if refresh_start < 0 or refresh_end < 0:
    raise SystemExit("Contents refresh method boundaries not found")
refresh = src[refresh_start:refresh_end]
anchor = '            if (token.startsWith("R:")) {'
positions = []
search_from = 0
while True:
    position = refresh.find(anchor, search_from)
    if position < 0:
        break
    positions.append(position)
    search_from = position + len(anchor)
if len(positions) < 2:
    raise SystemExit("Expected distinct raster row and legend branches in refresh(); found " + str(len(positions)))
vector_row = '''            if (!token.startsWith("R:")) {
                val vectorIndex = layers.indexOfFirst { it.id == id }
                val vector = layers.getOrNull(vectorIndex)
                if (vector != null) {
                    contents.addView(vectorLegendView(vector), LinearLayout.LayoutParams(-1, dp(25)).apply {
                        setMargins(dp(34), 0, dp(4), dp(4))
                    })
                }
            }
'''
position = positions[-1]
refresh = refresh[:position] + vector_row + refresh[position:]
src = src[:refresh_start] + refresh + src[refresh_end:]

# Render single-band grayscale like ArcGIS Pro: vertical ramp and source values.
gray_pattern = re.compile(
    r'(?ms)^([ \t]*)2 -> \{\n\1    heading\("Singleband grayscale • Band " \+ raster\.band\)\n'
    r'\1    addGradient\(listOf\(Color\.BLACK, Color\.WHITE\), "", true\)\n\1\}'
)
gray_match = gray_pattern.search(src)
if not gray_match:
    raise SystemExit("Single-band grayscale Contents renderer branch not found")
gray_branch = r"""
2 -> {
    heading("Singleband grayscale • Band " + raster.band)
    val row = LinearLayout(this).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }
    val bar = View(this).apply {
        background = android.graphics.drawable.GradientDrawable(
            android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
            intArrayOf(Color.WHITE, 0xff808080.toInt(), Color.BLACK)
        ).apply {
            cornerRadius = dp(2).toFloat()
            setStroke(dp(1), 0xff9aa5ad.toInt())
        }
    }
    val labels = LinearLayout(this).apply {
        orientation = LinearLayout.VERTICAL
        gravity = Gravity.CENTER_VERTICAL
        setPadding(dp(6), 0, 0, 0)
    }
    labels.addView(TextView(this).apply {
        text = if (raster.rasterMax.isFinite()) String.format(Locale.US, "%.6f", raster.rasterMax) else "Max: —"
        textSize = 9f
        setTextColor(uiText)
    })
    labels.addView(View(this), LinearLayout.LayoutParams(1, 0, 1f))
    labels.addView(TextView(this).apply {
        text = if (raster.rasterMin.isFinite()) String.format(Locale.US, "%.6f", raster.rasterMin) else "Min: —"
        textSize = 9f
        setTextColor(uiText)
    })
    row.addView(bar, LinearLayout.LayoutParams(dp(22), dp(60)))
    row.addView(labels, LinearLayout.LayoutParams(0, dp(60), 1f))
    panel.addView(row)
}
"""
gray_indent = gray_match.group(1)
gray_replacement = "\n".join(
    gray_indent + line if line else line
    for line in textwrap.dedent(gray_branch).strip("\n").splitlines()
)
src = src[:gray_match.start()] + gray_replacement + src[gray_match.end():]

method_anchor = "    private fun rasterLegendView(raster: GisRasterLayer): View {"
vector_method = '''    private fun vectorLegendView(layer: GisLayer): View {
        val style = layer.symbology
        val type = layer.geometryType.lowercase(Locale.ROOT)
        val isPoint = type.contains("point")
        val isLine = type.contains("line")
        val symbol = View(this).apply {
            background = android.graphics.drawable.GradientDrawable().apply {
                shape = if (isPoint) android.graphics.drawable.GradientDrawable.OVAL
                    else android.graphics.drawable.GradientDrawable.RECTANGLE
                val fillHex = if (isPoint) style.pointColor else if (isLine) style.lineColor else style.fillColor
                val fill = runCatching { Color.parseColor(fillHex) }.getOrDefault(0xff70a7d8.toInt())
                val outline = runCatching { Color.parseColor(style.outlineColor) }.getOrDefault(0xff233746.toInt())
                setColor(if (isLine) Color.TRANSPARENT else fill)
                setStroke(dp(if (isLine) 2 else 1), if (isLine) fill else outline)
                cornerRadius = dp(2).toFloat()
            }
            alpha = style.opacity.coerceIn(0.15f, 1f)
        }
        val description = when {
            isPoint -> "Point symbol"
            isLine -> "Line symbol"
            else -> "Polygon fill / outline"
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(symbol, LinearLayout.LayoutParams(
                if (isLine) dp(22) else dp(16),
                if (isLine) dp(3) else dp(15)
            ).apply { gravity = Gravity.CENTER_VERTICAL; setMargins(dp(1), 0, dp(7), 0) })
            addView(TextView(this@MainActivity).apply {
                text = description
                textSize = 9f
                setTextColor(uiMuted)
                maxLines = 1
                ellipsize = android.text.TextUtils.TruncateAt.END
            }, LinearLayout.LayoutParams(0, -2, 1f))
        }
    }

'''
src = replace_once(src, method_anchor, vector_method + method_anchor, "Vector Contents legend view")

# 4) Explicitly enable gestures as the map loads; this is especially important
# after prior tools have changed gesture state during an edit session.
map_anchor = "            map = m\n"
map_setup = '''            map = m
            runCatching { m.uiSettings.isZoomGesturesEnabled = true }
            runCatching { m.uiSettings.isRotateGesturesEnabled = true }
            runCatching { m.uiSettings.isScrollGesturesEnabled = true }
'''
src = replace_once(src, map_anchor, map_setup, "Map gesture defaults")

MAIN.write_text(src, encoding="utf-8")

# Single-band raster import needs its actual band count exposed from GDAL so
# the Contents legend defaults to grayscale rather than a misleading RGB row.
cpp = CPP.read_text(encoding="utf-8")
cpp_anchor = 'out << "{\\"width\\":" << outW << ",\\"height\\":" << outH << ",\\"minValue\\":" << mins[0] << ",\\"maxValue\\":" << maxs[0] << ",\\"topLeft\\":["'
cpp_replacement = 'out << "{\\"width\\":" << outW << ",\\"height\\":" << outH << ",\\"bandCount\\":" << bands << ",\\"minValue\\":" << mins[0] << ",\\"maxValue\\":" << maxs[0] << ",\\"topLeft\\":["'
if cpp.count(cpp_anchor) != 1:
    raise SystemExit("GDAL raster metadata JSON anchor not found")
cpp = cpp.replace(cpp_anchor, cpp_replacement, 1)
CPP.write_text(cpp, encoding="utf-8")

# Use renderer 2 for single-band rasters: grayscale legend and original min/max.
raster_anchor = '''                    topLeftLon = tl.getDouble(0), topLeftLat = tl.getDouble(1),
                    topRightLon = tr.getDouble(0), topRightLat = tr.getDouble(1),
                    bottomRightLon = br.getDouble(0), bottomRightLat = br.getDouble(1),
                    bottomLeftLon = bl.getDouble(0), bottomLeftLat = bl.getDouble(1),
                    rasterMin = metadata.optDouble("minValue", Double.NaN),'''
raster_replacement = '''                    topLeftLon = tl.getDouble(0), topLeftLat = tl.getDouble(1),
                    topRightLon = tr.getDouble(0), topRightLat = tr.getDouble(1),
                    bottomRightLon = br.getDouble(0), bottomRightLat = br.getDouble(1),
                    bottomLeftLon = bl.getDouble(0), bottomLeftLat = bl.getDouble(1),
                    renderer = if (metadata.optInt("bandCount", 1) < 3) 2 else 0,
                    rasterMin = metadata.optDouble("minValue", Double.NaN),'''
src = replace_once(src, raster_anchor, raster_replacement, "Single-band raster default renderer")
MAIN.write_text(src, encoding="utf-8")

# Source-level assertions catch accidental no-op changes before Gradle starts.
assert "return false\n    }\n\n    private fun renderSketchOverlay()" in src
assert "private fun vectorLegendView(layer: GisLayer)" in src
assert "if (isPolygonLayer) Expression.color(Color.parseColor(sym.outlineColor))" in src
assert "GradientDrawable.Orientation.TOP_BOTTOM" in src
assert "raster.rasterMax.isFinite()" in src and "raster.rasterMin.isFinite()" in src
assert "m.uiSettings.isRotateGesturesEnabled = true" in src
assert 'metadata.optInt("bandCount", 1) < 3' in src
assert 'bandCount' in cpp
print("Applied mixed vector/raster Contents legends, true single-band grayscale defaults, visible polygon outlines, and native pan/zoom/rotate editing gestures.")
