from pathlib import Path

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
src = MAIN.read_text(encoding="utf-8")

def replace_once(old, new, label):
    global src
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one source block, found {count}")
    src = src.replace(old, new, 1)

start = src.find("    private fun handleMapDrawingTouch(event: MotionEvent): Boolean {")
end = src.find("    private fun renderSketchOverlay()", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate drawing-touch handler boundaries.")
touch = '''    private fun handleMapDrawingTouch(event: MotionEvent): Boolean {
        val drawingMode = mode ?: return false
        if (drawingMode != "Point" && drawingMode != "MultiPoint" &&
            drawingMode != "Line" && drawingMode != "Polygon") return false

        // Vertex creation is handled by MapLibre's OnMapClickListener. Do not
        // consume touch events here: MapLibre must receive the complete stream
        // to recognize pinch zoom, two-finger pan and map rotation while editing.
        // Pointer events must never be converted into sketch vertices.
        return false
    }

'''
src = src[:start] + touch + src[end:]

old = "        val lineColorExpression = vectorColorExpression(layer, sym.lineColor)"
new = '''        val isPolygonLayer = layer.geometryType.lowercase(Locale.ROOT).contains("polygon")
        val lineColorExpression = if (isPolygonLayer) sym.outlineColor
            else vectorColorExpression(layer, sym.lineColor)'''
replace_once(old, new, "Polygon outline colour rendering")

anchor = '''            if (token.startsWith("R:")) {
                val raster = rasters.firstOrNull { it.id == id }
                if (raster != null) contents.addView(rasterLegendView(raster), LinearLayout.LayoutParams(-1, dp(66)).apply {
                    setMargins(dp(34), 0, dp(4), dp(5))
                })
            }
'''
new_anchor = '''            if (token.startsWith("R:")) {
                val raster = rasters.firstOrNull { it.id == id }
                if (raster != null) contents.addView(rasterLegendView(raster), LinearLayout.LayoutParams(-1, dp(66)).apply {
                    setMargins(dp(34), 0, dp(4), dp(5))
                })
            } else {
                val vector = layers.firstOrNull { it.id == id }
                if (vector != null) contents.addView(vectorLegendView(vector), LinearLayout.LayoutParams(-1, dp(34)).apply {
                    setMargins(dp(34), 0, dp(4), dp(4))
                })
            }
'''
replace_once(anchor, new_anchor, "Contents vector legend insertion")

method_anchor = "    private fun rasterLegendView(raster: GisRasterLayer): View {"
vector_method = '''    private fun vectorLegendView(layer: GisLayer): View {
        val style = layer.symbology
        val geometry = layer.geometryType.lowercase(Locale.ROOT)
        val symbol = View(this).apply {
            background = android.graphics.drawable.GradientDrawable().apply {
                when {
                    geometry.contains("point") -> shape = android.graphics.drawable.GradientDrawable.OVAL
                    else -> shape = android.graphics.drawable.GradientDrawable.RECTANGLE
                }
                val fill = runCatching {
                    Color.parseColor(if (geometry.contains("line")) style.lineColor
                        else if (geometry.contains("point")) style.pointColor else style.fillColor)
                }.getOrDefault(0xff70a7d8.toInt())
                val outline = runCatching { Color.parseColor(style.outlineColor) }
                    .getOrDefault(0xff233746.toInt())
                setColor(fill)
                setStroke(dp(2), outline)
                cornerRadius = dp(2).toFloat()
            }
            alpha = style.opacity.coerceIn(0.15f, 1f)
        }
        val description = when {
            geometry.contains("point") -> "Point symbol  •  Fill / Outline"
            geometry.contains("line") -> "Line symbol  •  " + style.lineColor
            else -> "Polygon  •  Fill / Outline"
        }
        return LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            addView(symbol, LinearLayout.LayoutParams(
                if (geometry.contains("line")) dp(24) else dp(17),
                if (geometry.contains("line")) dp(4) else dp(17)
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
replace_once(method_anchor, vector_method + method_anchor, "Vector legend view method")

replace_once(
    "            else -> listOf(Color.BLACK, Color.WHITE)\n        }.let { if (raster.reverseRamp) it.reversed() else it }",
    "            else -> listOf(0xff000000.toInt(), 0xff404040.toInt(), 0xff808080.toInt(), 0xffbfbfbf.toInt(), 0xffffffff.toInt())\n        }.let { if (raster.reverseRamp) it.reversed() else it }",
    "Default grayscale raster legend"
)

MAIN.write_text(src, encoding="utf-8")
assert "private fun vectorLegendView(layer: GisLayer)" in src
assert "MapLibre must receive the complete stream" in src
assert "val isPolygonLayer = layer.geometryType.lowercase(Locale.ROOT).contains(\"polygon\")" in src
assert "0xffbfbfbf.toInt()" in src
print("Applied: vector legends, explicit grayscale raster ramp, visible polygon outlines, and native map gestures during sketch/cut editing.")
