from pathlib import Path
import os
import re

root = Path("agis14/app/src/main")
main_path = root / "java/com/agis/app/MainActivity.kt"
runtime_path = root / "python/agis_runtime.py"
src = main_path.read_text(encoding="utf-8")

def add_import(line, anchor):
    global src
    if line not in src:
        if anchor not in src:
            raise SystemExit("Missing import anchor: " + anchor)
        src = src.replace(anchor, anchor + "\n" + line, 1)

add_import("import android.hardware.Sensor", "import android.location.Location")
add_import("import android.hardware.SensorEvent", "import android.hardware.Sensor")
add_import("import android.hardware.SensorEventListener", "import android.hardware.SensorEvent")
add_import("import android.hardware.SensorManager", "import android.hardware.SensorEventListener")
add_import("import android.view.Surface", "import android.view.MotionEvent")
add_import("import android.graphics.Typeface", "import android.view.Surface")
add_import("import org.locationtech.jts.operation.polygonize.Polygonizer", "import org.locationtech.jts.geom.Coordinate")
add_import("import org.locationtech.jts.operation.union.UnaryUnionOp", "import org.locationtech.jts.operation.polygonize.Polygonizer")
add_import("import java.util.UUID", "import java.util.Date")

# Session target and navigation state.
if "private var editTargetLayerId: String? = null" not in src:
    anchor = "    private var editSessionActive = false\n"
    fields = r'''    private var editTargetLayerId: String? = null
    private var cutPolygonSketchActive = false
    private lateinit var navigationPanel: LinearLayout
    private lateinit var navigationLocationText: TextView
    private lateinit var navigationFacingText: TextView
    private lateinit var navigationMovementText: TextView
    private lateinit var navigationSpeedText: TextView
    private var navigationEnabled = false
    private var navigationStartRequested = false
    private var navigationManager: LocationManager? = null
    private var navigationListener: LocationListener? = null
    private var navigationSensorManager: SensorManager? = null
    private var navigationSensor: Sensor? = null
    private var navigationHeadingDegrees: Double? = null
    private var navigationLastLocation: Location? = null
    private var navigationFollowHeading = true
    private val navigationDirectionSourceId = "agis-navigation-direction-source"
    private val navigationDirectionFillLayerId = "agis-navigation-direction-fill"
    private val navigationDirectionLineLayerId = "agis-navigation-direction-outline"
    private val navigationSensorListener = object : SensorEventListener {
        override fun onSensorChanged(event: SensorEvent) {
            val heading = if (event.sensor.type == Sensor.TYPE_ROTATION_VECTOR) {
                val matrix = FloatArray(9)
                SensorManager.getRotationMatrixFromVector(matrix, event.values)
                val adjusted = FloatArray(9)
                val axes = when (windowManager.defaultDisplay.rotation) {
                    Surface.ROTATION_90 -> Pair(SensorManager.AXIS_Y, SensorManager.AXIS_MINUS_X)
                    Surface.ROTATION_180 -> Pair(SensorManager.AXIS_MINUS_X, SensorManager.AXIS_MINUS_Y)
                    Surface.ROTATION_270 -> Pair(SensorManager.AXIS_MINUS_Y, SensorManager.AXIS_X)
                    else -> Pair(SensorManager.AXIS_X, SensorManager.AXIS_Y)
                }
                SensorManager.remapCoordinateSystem(matrix, axes.first, axes.second, adjusted)
                val orientation = FloatArray(3)
                SensorManager.getOrientation(adjusted, orientation)
                Math.toDegrees(orientation[0].toDouble())
            } else if (event.sensor.type == Sensor.TYPE_ORIENTATION && event.values.isNotEmpty()) {
                event.values[0].toDouble()
            } else return
            navigationHeadingDegrees = ((heading % 360.0) + 360.0) % 360.0
            updateNavigationReadout()
            if (navigationEnabled) {
                updateNavigationDirectionCone()
                if (navigationFollowHeading) followNavigationCamera()
            }
        }
        override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) {}
    }
'''
    if anchor not in src: raise SystemExit("Missing edit session state anchor")
    src = src.replace(anchor, anchor + fields, 1)

# Floating navigation information panel.
if "navigationPanel = LinearLayout(this)" not in src:
    anchor = "        toolProgressView = LinearLayout(this).apply {"
    panel = r'''        navigationPanel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(10), dp(12), dp(10))
            background = rounded(0xee1c2b38.toInt(), dp(10))
            elevation = dp(9).toFloat()
            visibility = View.GONE
        }
        fun navigationLabel(size: Float, bold: Boolean = false) = TextView(this).apply {
            textSize = size
            setTextColor(Color.WHITE)
            if (bold) setTypeface(null, Typeface.BOLD)
            setPadding(0, dp(2), 0, dp(2))
        }
        navigationPanel.addView(navigationLabel(14f, true).apply { text = "LIVE NAVIGATION" })
        navigationLocationText = navigationLabel(11f)
        navigationFacingText = navigationLabel(12f, true)
        navigationMovementText = navigationLabel(11f)
        navigationSpeedText = navigationLabel(11f)
        navigationPanel.addView(navigationLocationText)
        navigationPanel.addView(navigationFacingText)
        navigationPanel.addView(navigationMovementText)
        navigationPanel.addView(navigationSpeedText)
        navigationPanel.addView(smallButton("Stop Navigation") { stopNavigation() })
        mapFrame.addView(navigationPanel, FrameLayout.LayoutParams(dp(255), -2, Gravity.RIGHT or Gravity.TOP).apply {
            rightMargin = dp(10); topMargin = dp(10)
        })
'''
    if anchor not in src: raise SystemExit("Missing map progress panel anchor")
    src = src.replace(anchor, panel + anchor, 1)

# Ribbon entry points.
if 'Triple("➤", "Navigation") { toggleNavigation() }' not in src:
    old = '                Triple("◎", "Coordinate System") { mapProperties() }\n'
    new = '                Triple("◎", "Coordinate System") { mapProperties() },\n                Triple("➤", "Navigation") { toggleNavigation() }\n'
    if old not in src: raise SystemExit("Missing View ribbon anchor")
    src = src.replace(old, new, 1)

if 'Triple("✂", "Cut Polygon")' not in src:
    old = '                    Triple("⇧", "Export Layer") { exportFeatures() }\n'
    new = '''                    Triple("⇧", "Export Layer") { exportFeatures() },
                    Triple("✂", "Cut Polygon") { beginCutPolygon() },
                    Triple("⇢", "Polygon to Line") { convertEditLayerGeometry("PolygonToLine") },
                    Triple("⇢", "Line to Polygon") { convertEditLayerGeometry("LineToPolygon") }
'''
    if old not in src: raise SystemExit("Missing Edit > Modify anchor")
    src = src.replace(old, new, 1)

# Lock the layer list to the selected edit target during a session.
name_expr = chr(36) + "{layer.name}"
old = '                    setOnClickListener { active = index; selectedLayer = index; status.text = "Active layer: ' + name_expr + '" }\n'
new = '''                    setOnClickListener {
                        if (editSessionActive && editTargetLayerId != null && layer.id != editTargetLayerId) {
                            message("This edit session is locked to " + (layers.firstOrNull { it.id == editTargetLayerId }?.name ?: "the selected layer") + ". Save or cancel before switching.")
                        } else {
                            active = index; selectedLayer = index; status.text = "Active layer: " + layer.name
                        }
                    }
'''
if old in src:
    src = src.replace(old, new, 1)
old = '                row.addView(smallButton("⋮") { active = index; layerMenu() })\n'
new = '''                row.addView(smallButton("⋮") {
                    if (editSessionActive && editTargetLayerId != null && layer.id != editTargetLayerId) {
                        message("This edit session is locked to the selected layer.")
                    } else { active = index; layerMenu() }
                })
'''
if old in src: src = src.replace(old, new, 1)

# Single-source edit-session selection.
start = src.find("    private fun beginEditingSession() {")
end = src.find("    private fun confirmCancelEditing()", start)
if start < 0 or end < 0: raise SystemExit("Could not locate edit session methods")
replacement = r'''    private fun editTargetLayerIndex(): Int =
        layers.indexOfFirst { it.id == editTargetLayerId }

    private fun requireEditTargetIndex(): Int? {
        if (!editSessionActive) {
            message("Start Editing and choose a source layer first.")
            return null
        }
        val index = editTargetLayerIndex()
        if (index !in layers.indices) {
            message("The selected edit layer is no longer available. Cancel and start editing again.")
            return null
        }
        active = index
        selectedLayer = index
        return index
    }

    private fun beginEditingSession() {
        if (editSessionActive) return
        val editable = layers.indices.filter { index ->
            val layer = layers[index]
            layer.sourcePath.isNotBlank() && layer.sourceFormat in listOf("Shapefile", "FileGDB")
        }
        if (editable.isEmpty()) {
            message("No editable source layer is loaded. Load a Shapefile ZIP or File Geodatabase first.")
            return
        }
        var choice = 0
        val labels = editable.map { index ->
            val layer = layers[index]
            layer.name + "  •  " + layer.geometryType + "  •  " + layer.sourceFormat
        }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle("Choose the layer to edit")
            .setSingleChoiceItems(labels, 0) { _, which -> choice = which }
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Start Editing") { _, _ ->
                val index = editable.getOrNull(choice) ?: return@setPositiveButton
                val layer = layers[index]
                active = index
                selectedLayer = index
                selectedFeature = -1
                editTargetLayerId = layer.id
                editSessionSnapshot = projectSnapshot()
                editSessionActive = true
                undoHistory.clear(); redoHistory.clear()
                status.text = "Editing " + layer.name + " • only this source layer will be saved"
                showRibbonTab("Edit")
                render(); refresh()
            }
            .show()
    }

'''
src = src[:start] + replacement + src[end:]

# Clear target ID on Cancel/Stop.
for method_start, method_end in [
    ("    private fun cancelEditingSession() {", "    private fun stopEditing()"),
    ("    private fun stopEditing() {", "    private fun saveAndStopEditing()")
]:
    a = src.find(method_start)
    b = src.find(method_end, a + 1)
    if a >= 0 and b > a:
        block = src[a:b]
        if "editTargetLayerId = null" not in block:
            block = block.replace("        editSessionActive = false\n", "        editSessionActive = false\n        editTargetLayerId = null\n", 1)
            src = src[:a] + block + src[b:]

# Save the one selected source layer only.
old = '        val writable = layers.filter { it.sourceFormat == "Shapefile" || it.sourceFormat == "FileGDB" }\n'
new = '''        val targetIndex = editTargetLayerIndex()
        if (targetIndex !in layers.indices) { message("Choose an editable layer before saving."); return }
        val targetLayer = layers[targetIndex]
        if (targetLayer.sourcePath.isBlank() || targetLayer.sourceFormat !in listOf("Shapefile", "FileGDB")) {
            message("The selected layer has no writable Shapefile or File Geodatabase source.")
            return
        }
        val writable = listOf(targetLayer)
'''
if old not in src: raise SystemExit("Could not locate source save list")
src = src.replace(old, new, 1)

# Keep ordinary digitizing on the edit target. Cut Polygon uses the existing line sketch overlay.
old = '    private fun beginSketch(type: String) {\n'
new = '''    private fun beginSketch(type: String) {
        cutPolygonSketchActive = false
        if (editSessionActive) {
            val target = editTargetLayerIndex()
            if (target !in layers.indices) { message("The edit target layer is unavailable."); return }
            active = target; selectedLayer = target
        }
'''
if old not in src: raise SystemExit("Missing beginSketch")
src = src.replace(old, new, 1)

old = '        val vertices = sketch.toList()\n        val outputType = when (drawingMode) {\n'
new = '''        val vertices = sketch.toList()
        if (cutPolygonSketchActive) return finishCutPolygonSketch(vertices)
        val outputType = when (drawingMode) {
'''
if old not in src: raise SystemExit("Missing finishSketch vertices block")
src = src.replace(old, new, 1)

# Add geometry conversions and polygon splitting.
if "private fun convertEditLayerGeometry(operation: String)" not in src:
    anchor = "    private fun beginMapEdit(editMode: String, instruction: String) {\n"
    methods = r'''    private fun convertEditLayerGeometry(operation: String) {
        val targetIndex = requireEditTargetIndex() ?: return
        val layer = layers[targetIndex]
        if (layer.features.isEmpty()) { message("The selected layer contains no features."); return }
        val factory = GeometryFactory()
        try {
            val converted = when (operation) {
                "PolygonToLine" -> {
                    require(layer.geometryType in listOf("Polygon", "MultiPolygon")) {
                        "Polygon to Line requires a Polygon or MultiPolygon layer."
                    }
                    layer.features.map { feature ->
                        val lines = extractLineParts(feature.geometry.boundary)
                        require(lines.isNotEmpty()) { "A polygon boundary could not be converted to linework." }
                        GisFeature(id = feature.id,
                            geometry = factory.createMultiLineString(lines.toTypedArray()),
                            attributes = LinkedHashMap(feature.attributes))
                    }
                }
                "LineToPolygon" -> {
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
                }
                else -> error("Unknown geometry conversion.")
            }
            pushUndo()
            layer.features.clear()
            layer.features.addAll(converted)
            layer.geometryType = if (operation == "PolygonToLine") "MultiLineString" else "MultiPolygon"
            selectedFeature = -1
            status.text = (if (operation == "PolygonToLine") "Polygon to Line" else "Line to Polygon") +
                " updated " + converted.size + " features in " + layer.name + " • Save and Stop Editing to update the source"
            render(); refresh()
        } catch (e: Exception) {
            message("Geometry conversion was not applied.\n\n" + (e.message ?: e.javaClass.simpleName))
        }
    }

    private fun extractLineParts(geometry: Geometry): List<org.locationtech.jts.geom.LineString> {
        if (geometry is org.locationtech.jts.geom.LineString) return listOf(geometry)
        val result = mutableListOf<org.locationtech.jts.geom.LineString>()
        for (index in 0 until geometry.numGeometries) result.addAll(extractLineParts(geometry.getGeometryN(index)))
        return result
    }

    private fun extractPolygonParts(geometry: Geometry): List<org.locationtech.jts.geom.Polygon> {
        if (geometry is org.locationtech.jts.geom.Polygon) return listOf(geometry)
        val result = mutableListOf<org.locationtech.jts.geom.Polygon>()
        for (index in 0 until geometry.numGeometries) result.addAll(extractPolygonParts(geometry.getGeometryN(index)))
        return result
    }

    private fun beginCutPolygon() {
        val targetIndex = requireEditTargetIndex() ?: return
        val layer = layers[targetIndex]
        if (layer.geometryType !in listOf("Polygon", "MultiPolygon")) {
            message("Cut Polygon requires the chosen edit layer to contain polygons.")
            return
        }
        if (selectedLayer != targetIndex || selectedFeature !in layer.features.indices) {
            message("Use Select Features and tap the polygon you want to cut first.")
            return
        }
        val geometry = layer.features[selectedFeature].geometry
        if (geometry !is org.locationtech.jts.geom.Polygon && geometry !is org.locationtech.jts.geom.MultiPolygon) {
            message("The selected feature is not a polygon.")
            return
        }
        cutPolygonSketchActive = true
        mode = "Line"
        sketch.clear()
        lastSketchTapTime = 0L
        status.text = "Draw a cutting line across the selected polygon • start and end beyond its boundary • Finish Sketch"
    }

    private fun finishCutPolygonSketch(vertices: List<LatLng>): Boolean {
        if (vertices.size < 2) {
            status.text = "A cutting line needs at least two vertices."
            return false
        }
        val targetIndex = requireEditTargetIndex() ?: return false
        val layer = layers[targetIndex]
        if (selectedLayer != targetIndex || selectedFeature !in layer.features.indices) {
            status.text = "Select one polygon feature in the edit layer before cutting."
            return false
        }
        val featureIndex = selectedFeature
        val originalFeature = layer.features[featureIndex]
        val original = originalFeature.geometry
        if (original !is org.locationtech.jts.geom.Polygon && original !is org.locationtech.jts.geom.MultiPolygon) {
            status.text = "The selected feature is not a polygon."
            return false
        }
        return try {
            val cutter = GeometryFactory().createLineString(
                vertices.map { Coordinate(it.longitude, it.latitude) }.toTypedArray()
            )
            val noded = UnaryUnionOp.union(listOf(original.boundary, cutter))
            val polygonizer = Polygonizer()
            polygonizer.add(noded)
            val candidates = polygonizer.polygons.filterIsInstance<org.locationtech.jts.geom.Polygon>()
                .filter { original.covers(it.interiorPoint) }
            val pieces = candidates.flatMap { extractPolygonParts(original.intersection(it)) }
                .filter { it.area > 1e-15 }.distinctBy { it.toText() }
            if (pieces.size < 2) {
                status.text = "The line did not split the polygon. Draw it completely across the polygon and finish again."
                false
            } else {
                val areaSum = pieces.sumOf { it.area }
                val allowedDifference = (original.area * 0.02).coerceAtLeast(1e-12)
                require(kotlin.math.abs(areaSum - original.area) <= allowedDifference) {
                    "The cut does not fully partition the polygon. Extend the line beyond both sides of the boundary."
                }
                pushUndo()
                val isMulti = original is org.locationtech.jts.geom.MultiPolygon
                val replacements = pieces.mapIndexed { index, polygon ->
                    val resultGeometry: Geometry = if (isMulti) GeometryFactory().createMultiPolygon(arrayOf(polygon)) else polygon
                    GisFeature(
                        id = if (index == 0) originalFeature.id else UUID.randomUUID().toString(),
                        geometry = resultGeometry,
                        attributes = LinkedHashMap(originalFeature.attributes)
                    )
                }
                layer.features.removeAt(featureIndex)
                layer.features.addAll(featureIndex, replacements)
                selectedFeature = featureIndex
                sketch.clear()
                mode = null
                cutPolygonSketchActive = false
                lastSketchTapTime = 0L
                renderSketchOverlay()
                render(); refresh()
                status.text = "Cut Polygon completed • " + replacements.size + " polygon parts created in " + layer.name + " • Save and Stop Editing to update the source"
                true
            }
        } catch (e: Exception) {
            status.text = "Cut Polygon failed • " + (e.message ?: e.javaClass.simpleName)
            false
        }
    }

'''
    if anchor not in src: raise SystemExit("Missing geometry helper insertion point")
    src = src.replace(anchor, methods + anchor, 1)

# Cancel Sketch should also clear Cut Polygon's mode flag.
if "private fun cancelSketch() {\n        cutPolygonSketchActive = false" not in src:
    if "    private fun cancelSketch() {\n" not in src: raise SystemExit("Missing cancelSketch")
    src = src.replace("    private fun cancelSketch() {\n", "    private fun cancelSketch() {\n        cutPolygonSketchActive = false\n", 1)

# Live GPS + compass navigation.
if "private fun toggleNavigation()" not in src:
    anchor = "    private fun placemarkMenu()"
    pos = src.find(anchor)
    nav = r'''    private fun toggleNavigation() {
        if (navigationEnabled || navigationStartRequested) stopNavigation()
        else startNavigation()
    }

    private fun startNavigation() {
        if (navigationEnabled) { navigationPanel.visibility = View.VISIBLE; return }
        val fine = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (!fine && !coarse) {
            navigationStartRequested = true
            ActivityCompat.requestPermissions(this,
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                locationPermissionCode)
            return
        }
        val manager = getSystemService(LOCATION_SERVICE) as LocationManager
        val providers = if (fine) listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
            else listOf(LocationManager.NETWORK_PROVIDER)
        val enabled = providers.filter { runCatching { manager.isProviderEnabled(it) }.getOrDefault(false) }
        if (enabled.isEmpty()) { message("Enable GPS or network location on the tablet to use Navigation."); return }

        navigationEnabled = true
        navigationStartRequested = false
        navigationPanel.visibility = View.VISIBLE
        navigationManager = manager
        navigationSensorManager = getSystemService(SENSOR_SERVICE) as SensorManager
        val sensorManager = navigationSensorManager!!
        navigationSensor = sensorManager.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR)
            ?: sensorManager.getDefaultSensor(Sensor.TYPE_ORIENTATION)
        if (navigationSensor != null) {
            sensorManager.registerListener(navigationSensorListener, navigationSensor, SensorManager.SENSOR_DELAY_UI)
        } else {
            navigationHeadingDegrees = null
            navigationFacingText.text = "Facing: Compass sensor unavailable"
        }
        val listener = object : LocationListener {
            override fun onLocationChanged(location: Location) { navigationLocationFix(location) }
            @Deprecated("Deprecated by Android")
            override fun onStatusChanged(provider: String?, status: Int, extras: Bundle?) {}
            override fun onProviderEnabled(provider: String) {}
            override fun onProviderDisabled(provider: String) {
                navigationMovementText.text = "Movement: " + provider + " location disabled"
            }
        }
        navigationListener = listener
        val cached = enabled.mapNotNull { provider -> runCatching { manager.getLastKnownLocation(provider) }.getOrNull() }
            .maxByOrNull { it.time }
        if (cached != null) navigationLocationFix(cached)
        else navigationLocationText.text = "Position: waiting for GPS/network fix…"
        var requested = 0
        try {
            enabled.forEach { provider ->
                manager.requestLocationUpdates(provider, 1000L, 1f, listener, Looper.getMainLooper())
                requested++
            }
        } catch (e: SecurityException) {
            stopNavigation()
            message("Location permission was revoked. Allow location and try again.")
            return
        } catch (e: Exception) {
            if (requested == 0) {
                stopNavigation()
                message("Could not start location tracking: " + (e.message ?: e.javaClass.simpleName))
                return
            }
        }
        updateNavigationReadout()
        followNavigationCamera()
        status.text = "Navigation active • GPS location and device sensors"
    }

    private fun stopNavigation() {
        navigationEnabled = false
        navigationStartRequested = false
        navigationListener?.let { listener -> runCatching { navigationManager?.removeUpdates(listener) } }
        navigationListener = null
        navigationManager = null
        navigationSensorManager?.unregisterListener(navigationSensorListener)
        navigationSensorManager = null
        navigationSensor = null
        removeNavigationDirectionCone()
        if (::navigationPanel.isInitialized) navigationPanel.visibility = View.GONE
        status.text = "Navigation stopped"
    }

    private fun navigationLocationFix(location: Location) {
        if (!navigationEnabled) return
        navigationLastLocation = location
        val index = layers.indexOfFirst { it.name == "My Location" && it.geometryType == "Point" && it.sourcePath.isBlank() }
        val pointGeometry = GeometryFactory().createPoint(Coordinate(location.longitude, location.latitude))
        val markerIndex: Int
        if (index < 0) {
            val markerLayer = GisLayer(name = "My Location", geometryType = "Point")
            markerLayer.features.add(GisFeature(geometry = pointGeometry, attributes = linkedMapOf("name" to "Current position")))
            layers.add(markerLayer)
            markerIndex = layers.lastIndex
            refresh()
        } else {
            markerIndex = index
            val markerLayer = layers[markerIndex]
            if (markerLayer.features.isEmpty()) {
                markerLayer.features.add(GisFeature(geometry = pointGeometry, attributes = linkedMapOf("name" to "Current position")))
            } else markerLayer.features[0].geometry = pointGeometry
        }
        layers[markerIndex].features.firstOrNull()?.attributes?.set("accuracy_m", String.format(Locale.US, "%.1f", location.accuracy))
        render()
        updateNavigationReadout()
        updateNavigationDirectionCone()
        followNavigationCamera()
    }


    // Draw a translucent blue heading cone with MapLibre GeoJSON layers.
    private fun updateNavigationDirectionCone() {
        if (!navigationEnabled) return
        val currentMap = map ?: return
        val location = navigationLastLocation ?: return
        val heading = navigationHeadingDegrees ?: run {
            removeNavigationDirectionCone()
            return
        }

        val radiusMeters = maxOf(55.0, (location.accuracy.toDouble() * 2.2).coerceAtMost(100.0))
        val center = org.maplibre.geojson.Point.fromLngLat(location.longitude, location.latitude)
        val ring = mutableListOf<org.maplibre.geojson.Point>()
        ring.add(center)

        var relativeBearing = -34.0
        while (relativeBearing <= 34.01) {
            val bearingRadians = Math.toRadians(heading + relativeBearing)
            val angularDistance = radiusMeters / 6371000.0
            val latitudeRadians = Math.toRadians(location.latitude)
            val longitudeRadians = Math.toRadians(location.longitude)
            val destinationLatitude = kotlin.math.asin(
                kotlin.math.sin(latitudeRadians) * kotlin.math.cos(angularDistance) +
                    kotlin.math.cos(latitudeRadians) * kotlin.math.sin(angularDistance) * kotlin.math.cos(bearingRadians)
            )
            val destinationLongitude = longitudeRadians + kotlin.math.atan2(
                kotlin.math.sin(bearingRadians) * kotlin.math.sin(angularDistance) * kotlin.math.cos(latitudeRadians),
                kotlin.math.cos(angularDistance) - kotlin.math.sin(latitudeRadians) * kotlin.math.sin(destinationLatitude)
            )
            ring.add(org.maplibre.geojson.Point.fromLngLat(
                Math.toDegrees(destinationLongitude),
                Math.toDegrees(destinationLatitude)
            ))
            relativeBearing += 4.0
        }
        ring.add(center)

        val polygon = org.maplibre.geojson.Polygon.fromLngLats(listOf(ring))
        val feature = org.maplibre.geojson.Feature.fromGeometry(polygon)
        val collection = org.maplibre.geojson.FeatureCollection.fromFeatures(listOf(feature))

        currentMap.getStyle { style ->
            try {
                val source = style.getSourceAs<org.maplibre.android.style.sources.GeoJsonSource>(navigationDirectionSourceId)
                if (source == null) {
                    style.addSource(org.maplibre.android.style.sources.GeoJsonSource(navigationDirectionSourceId, collection))
                } else {
                    source.setGeoJson(collection)
                }

                if (style.getLayer(navigationDirectionFillLayerId) == null) {
                    style.addLayer(
                        org.maplibre.android.style.layers.FillLayer(
                            navigationDirectionFillLayerId, navigationDirectionSourceId
                        ).withProperties(
                            org.maplibre.android.style.layers.PropertyFactory.fillColor(Color.rgb(25, 105, 255)),
                            org.maplibre.android.style.layers.PropertyFactory.fillOpacity(0.30f)
                        )
                    )
                }
                if (style.getLayer(navigationDirectionLineLayerId) == null) {
                    style.addLayer(
                        org.maplibre.android.style.layers.LineLayer(
                            navigationDirectionLineLayerId, navigationDirectionSourceId
                        ).withProperties(
                            org.maplibre.android.style.layers.PropertyFactory.lineColor(Color.rgb(25, 105, 255)),
                            org.maplibre.android.style.layers.PropertyFactory.lineOpacity(0.55f),
                            org.maplibre.android.style.layers.PropertyFactory.lineWidth(1.5f)
                        )
                    )
                }
            } catch (e: Exception) {
                status.text = "Navigation direction overlay unavailable • " + (e.message ?: e.javaClass.simpleName)
            }
        }
    }

    private fun removeNavigationDirectionCone() {
        val currentMap = map ?: return
        currentMap.getStyle { style ->
            runCatching { style.removeLayer(navigationDirectionLineLayerId) }
            runCatching { style.removeLayer(navigationDirectionFillLayerId) }
            runCatching { style.removeSource(navigationDirectionSourceId) }
        }
    }

    private fun navigationDirection(degrees: Double): String {
        val labels = arrayOf("N", "NE", "E", "SE", "S", "SW", "W", "NW")
        val normalized = ((degrees % 360.0) + 360.0) % 360.0
        return labels[((normalized + 22.5) / 45.0).toInt() % 8]
    }

    private fun updateNavigationReadout() {
        if (!::navigationPanel.isInitialized) return
        val location = navigationLastLocation
        navigationLocationText.text = if (location == null) {
            "Position: waiting for GPS/network fix…"
        } else {
            String.format(Locale.US, "Position: %.5f, %.5f\nAccuracy: ±%.1f m",
                location.latitude, location.longitude, location.accuracy)
        }
        val heading = navigationHeadingDegrees
        navigationFacingText.text = if (heading == null) "Facing: Compass unavailable"
            else "Facing: " + navigationDirection(heading) + " • " + String.format(Locale.US, "%.0f°", heading)
        if (location != null && location.hasBearing() && location.hasSpeed() && location.speed >= 1.0f) {
            val bearing = location.bearing.toDouble()
            navigationMovementText.text = "Moving: " + navigationDirection(bearing) + " • " +
                String.format(Locale.US, "%.0f°", bearing)
        } else navigationMovementText.text = "Moving: no reliable movement bearing"
        navigationSpeedText.text = if (location != null && location.hasSpeed())
            String.format(Locale.US, "Speed: %.1f km/h", location.speed * 3.6f)
        else "Speed: unavailable"
    }

    private fun followNavigationCamera() {
        if (!navigationEnabled) return
        val location = navigationLastLocation ?: return
        val currentMap = map ?: return
        val current = currentMap.cameraPosition
        val heading = if (navigationFollowHeading) navigationHeadingDegrees ?: current.bearing else current.bearing
        val camera = CameraPosition.Builder()
            .target(LatLng(location.latitude, location.longitude))
            .zoom(maxOf(current.zoom, 16.5))
            .tilt(40.0)
            .bearing(heading)
            .build()
        currentMap.animateCamera(CameraUpdateFactory.newCameraPosition(camera))
    }

'''
    if pos < 0: raise SystemExit("Missing placemark insertion point")
    src = src[:pos] + nav + src[pos:]

# Navigation shares the existing runtime location permission callback.
old = '''            if (grantResults.any { it == PackageManager.PERMISSION_GRANTED }) currentLocation()
            else status.text = "Location permission denied • allow location to use My location placemarks"
'''
new = '''            if (grantResults.any { it == PackageManager.PERMISSION_GRANTED }) {
                if (navigationStartRequested) startNavigation() else currentLocation()
            } else {
                navigationStartRequested = false
                status.text = "Location permission denied • Navigation is unavailable"
            }
'''
if old not in src: raise SystemExit("Could not locate original location permission callback")
src = src.replace(old, new, 1)

# Release GPS and sensor listeners when Activity is destroyed.
if "override fun onDestroy()" not in src:
    anchor = "    private fun placemarkMenu()"
    src = src.replace(anchor, "    override fun onDestroy() {\n        stopNavigation()\n        super.onDestroy()\n    }\n\n" + anchor, 1)

# Required source checks before write.
for required in [
    "Choose the layer to edit",
    "val writable = listOf(targetLayer)",
    "private fun convertEditLayerGeometry(operation: String)",
    "private fun beginCutPolygon()",
    "private fun toggleNavigation()",
    "Sensor.TYPE_ROTATION_VECTOR",
    "private fun updateNavigationDirectionCone()",
    "PropertyFactory.fillOpacity(0.30f)",
    "GeoJsonSource(navigationDirectionSourceId, collection)"
]:
    if required not in src: raise SystemExit("Feature patch check failed: " + required)
main_path.write_text(src, encoding="utf-8")

# Append a type-aware OGR writer used only when a geometry conversion changes
# the source layer's declared geometry family.
runtime = runtime_path.read_text(encoding="utf-8")
if "__agis_geometry_aware_overwrite" not in runtime:
    runtime += r'''

# ---- Geometry-type-aware edit-session overwrite -----------------------------
__agis_original_overwrite_vector_layer = overwrite_vector_layer

def __agis_geometry_aware_overwrite(source_path, layer_name, geojson_text):
    import glob
    import json
    import os
    import shutil
    import uuid
    from osgeo import ogr, osr

    incoming = json.loads(geojson_text)
    items = incoming.get("features", [])
    if not items:
        return __agis_original_overwrite_vector_layer(source_path, layer_name, geojson_text)

    probe = ogr.Open(source_path, 0)
    if probe is None:
        raise RuntimeError("Could not inspect the selected source layer.")
    old_layer = probe.GetLayerByName(layer_name)
    if old_layer is None:
        probe = None
        raise RuntimeError("Selected source layer not found: " + layer_name)
    old_type = ogr.GT_Flatten(old_layer.GetGeomType())
    probe = None

    geometry_types = set()
    for item in items:
        geom_json = item.get("geometry")
        if not geom_json:
            continue
        geometry = ogr.CreateGeometryFromJson(json.dumps(geom_json))
        if geometry is None:
            raise RuntimeError("Could not parse a converted geometry.")
        geometry_types.add(ogr.GT_Flatten(geometry.GetGeometryType()))
    if len(geometry_types) != 1:
        raise RuntimeError("Every feature in a converted layer must have one geometry type.")
    new_type = next(iter(geometry_types))
    compatible = (
        {ogr.wkbPoint, ogr.wkbMultiPoint},
        {ogr.wkbLineString, ogr.wkbMultiLineString},
        {ogr.wkbPolygon, ogr.wkbMultiPolygon},
    )
    if old_type == new_type or any(old_type in family and new_type in family for family in compatible):
        return __agis_original_overwrite_vector_layer(source_path, layer_name, geojson_text)

    def add_fields(old_definition, destination_layer):
        names = set()
        for index in range(old_definition.GetFieldCount()):
            old_field = old_definition.GetFieldDefn(index)
            name = old_field.GetNameRef()
            new_field = ogr.FieldDefn(name, old_field.GetType())
            try:
                new_field.SetSubType(old_field.GetSubType())
                new_field.SetWidth(old_field.GetWidth())
                new_field.SetPrecision(old_field.GetPrecision())
            except Exception:
                pass
            if destination_layer.CreateField(new_field) != 0:
                raise RuntimeError("Could not recreate field " + name)
            names.add(name)
        extras = []
        for item in items:
            for name in (item.get("properties") or {}).keys():
                if name not in names and name not in extras:
                    extras.append(name)
        for name in extras:
            if source_path.lower().endswith(".shp") and len(name) > 10:
                raise RuntimeError("Shapefile field names are limited to 10 characters: " + name)
            if destination_layer.CreateField(ogr.FieldDefn(name, ogr.OFTString)) != 0:
                raise RuntimeError("Could not add edited field " + name)
            names.add(name)

    def write_features(destination_layer):
        target_srs = destination_layer.GetSpatialRef()
        transform = None
        if target_srs is not None:
            wgs84 = osr.SpatialReference()
            wgs84.ImportFromEPSG(4326)
            if not target_srs.IsSame(wgs84):
                transform = osr.CoordinateTransformation(wgs84, target_srs)
        definition = destination_layer.GetLayerDefn()
        for item in items:
            geom_json = item.get("geometry")
            if not geom_json:
                continue
            geometry = ogr.CreateGeometryFromJson(json.dumps(geom_json))
            if geometry is None:
                raise RuntimeError("GDAL could not parse a converted feature geometry.")
            if transform is not None and geometry.Transform(transform) != 0:
                raise RuntimeError("Could not transform converted geometry to the source CRS.")
            feature = ogr.Feature(definition)
            props = item.get("properties") or {}
            for field_index in range(definition.GetFieldCount()):
                name = definition.GetFieldDefn(field_index).GetNameRef()
                if name in props and props[name] is not None:
                    feature.SetField(field_index, str(props[name]))
            feature.SetGeometry(geometry)
            if destination_layer.CreateFeature(feature) != 0:
                raise RuntimeError("Could not write a converted feature to the staged source layer.")
            feature = None
        destination_layer.SyncToDisk()

    if source_path.lower().endswith(".shp"):
        folder = os.path.dirname(source_path) or "."
        base = os.path.splitext(source_path)[0]
        stem = os.path.basename(base)
        suffix = "_agis_tmp_" + uuid.uuid4().hex
        temp_path = os.path.join(folder, stem + suffix + ".shp")
        temp_base = os.path.splitext(temp_path)[0]
        backup_dir = os.path.join(folder, stem + suffix + "_backup")
        os.makedirs(backup_dir, exist_ok=True)

        dataset = ogr.Open(source_path, 0)
        old_layer = dataset.GetLayerByName(layer_name)
        definition = old_layer.GetLayerDefn()
        spatial_ref = old_layer.GetSpatialRef()
        spatial_ref = spatial_ref.Clone() if spatial_ref is not None else None
        dataset = None

        driver = ogr.GetDriverByName("ESRI Shapefile")
        staged = driver.CreateDataSource(temp_path)
        if staged is None:
            shutil.rmtree(backup_dir, ignore_errors=True)
            raise RuntimeError("Could not create a staged Shapefile.")
        rebuilt = staged.CreateLayer(layer_name, srs=spatial_ref, geom_type=new_type)
        if rebuilt is None:
            staged = None
            shutil.rmtree(backup_dir, ignore_errors=True)
            raise RuntimeError("Could not create the converted Shapefile geometry schema.")
        add_fields(definition, rebuilt)
        write_features(rebuilt)
        staged.FlushCache()
        staged = None

        original_files = {}
        for candidate in glob.glob(os.path.join(folder, stem + ".*")):
            original_files[os.path.splitext(candidate)[1].lower()] = candidate
        staged_files = {}
        for candidate in glob.glob(temp_base + ".*"):
            staged_files[os.path.splitext(candidate)[1].lower()] = candidate
        if not {".shp", ".shx", ".dbf"}.issubset(staged_files):
            shutil.rmtree(backup_dir, ignore_errors=True)
            raise RuntimeError("Staged Shapefile is incomplete; original source was not replaced.")
        for extension, candidate in original_files.items():
            shutil.copy2(candidate, os.path.join(backup_dir, os.path.basename(candidate)))
        try:
            for extension in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
                destination = original_files.get(extension, base + extension)
                new_file = staged_files.get(extension)
                if new_file:
                    os.replace(new_file, destination)
                elif extension in (".prj", ".cpg") and extension not in original_files:
                    pass
            for extension in (".sbn", ".sbx", ".qix"):
                old_file = original_files.get(extension)
                if old_file and os.path.exists(old_file):
                    os.remove(old_file)
        except Exception:
            for candidate in glob.glob(os.path.join(backup_dir, "*")):
                extension = os.path.splitext(candidate)[1].lower()
                shutil.copy2(candidate, original_files.get(extension, base + extension))
            raise
        finally:
            shutil.rmtree(backup_dir, ignore_errors=True)
            for candidate in glob.glob(temp_base + ".*"):
                try:
                    os.remove(candidate)
                except OSError:
                    pass
        return "Rebuilt " + layer_name + " as " + ogr.GeometryTypeToName(new_type) + " and wrote " + str(len(items)) + " features."

    if os.path.isdir(source_path) and source_path.lower().endswith(".gdb"):
        parent = os.path.dirname(source_path)
        name = os.path.basename(source_path)
        suffix = "_agis_tmp_" + uuid.uuid4().hex
        temp_path = os.path.join(parent, name + suffix + ".gdb")
        backup_path = os.path.join(parent, name + suffix + "_backup.gdb")
        shutil.copytree(source_path, temp_path)
        try:
            dataset = ogr.Open(temp_path, 1)
            if dataset is None:
                raise RuntimeError("Staged File Geodatabase cannot be opened for update.")
            layer_index = next((i for i in range(dataset.GetLayerCount())
                                if dataset.GetLayer(i).GetName() == layer_name), -1)
            if layer_index < 0:
                raise RuntimeError("Selected feature class not found in staged File Geodatabase.")
            old_layer = dataset.GetLayer(layer_index)
            definition = old_layer.GetLayerDefn()
            spatial_ref = old_layer.GetSpatialRef()
            spatial_ref = spatial_ref.Clone() if spatial_ref is not None else None
            if dataset.DeleteLayer(layer_index) != 0:
                raise RuntimeError("File Geodatabase driver cannot replace this feature class schema.")
            rebuilt = dataset.CreateLayer(layer_name, srs=spatial_ref, geom_type=new_type)
            if rebuilt is None:
                raise RuntimeError("File Geodatabase driver cannot create the converted feature class.")
            add_fields(definition, rebuilt)
            write_features(rebuilt)
            dataset.FlushCache()
            dataset = None
            os.replace(source_path, backup_path)
            try:
                os.replace(temp_path, source_path)
            except Exception:
                os.replace(backup_path, source_path)
                raise
            shutil.rmtree(backup_path, ignore_errors=True)
            return "Rebuilt " + layer_name + " as " + ogr.GeometryTypeToName(new_type) + " and wrote " + str(len(items)) + " features."
        finally:
            shutil.rmtree(temp_path, ignore_errors=True)
            if os.path.exists(backup_path) and not os.path.exists(source_path):
                os.replace(backup_path, source_path)

    raise RuntimeError("Geometry type changes are supported only for Shapefile and File Geodatabase sources.")

overwrite_vector_layer = __agis_geometry_aware_overwrite
'''
    runtime_path.write_text(runtime, encoding="utf-8")

print("aGIS geometry editing and live navigation patch applied.")
