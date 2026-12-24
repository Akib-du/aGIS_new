#!/usr/bin/env python3
"""Rebuild MapLibre overlays after rotation and select only visible vector layers."""

from pathlib import Path

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = MAIN.read_text(encoding="utf-8")

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    return text.replace(old, new, 1)

# Persist a compact pointer in the Bundle; large GeoJSON/project data stays in
# an app-private cache file so Binder's saved-state transaction limit is safe.
if "AGIS_ROTATION_STATE_FILE_KEY" not in source:
    source = replace_once(
        source,
        'private const val AGIS_STATE_CAMERA_TILT = "agis.rotation.camera.tilt"',
        'private const val AGIS_STATE_CAMERA_TILT = "agis.rotation.camera.tilt"\nprivate const val AGIS_ROTATION_STATE_FILE_KEY = "agis.rotation.state.file"',
        "rotation snapshot key",
    )

restore_fallback = '''        } else {
            restoredCameraPosition = cameraPositionFromBundle(savedInstanceState)
            restoreRotationStateFromBundle(savedInstanceState)
        }'''
source = replace_once(
    source,
    '''        } else {
            restoredCameraPosition = cameraPositionFromBundle(savedInstanceState)
        }''',
    restore_fallback,
    "restore saved-state project fallback",
)

if "private fun restoreRotationStateFromBundle(state: Bundle?)" not in source:
    persistence_methods = r'''    private fun restoreRotationStateFromBundle(state: Bundle?) {
        val path = state?.getString(AGIS_ROTATION_STATE_FILE_KEY) ?: return
        val file = File(path)
        if (!file.isFile) return
        runCatching {
            val root = JSONObject(file.readText())
            val loaded = GisProject.decode(root.getString("project"))
            layers.clear()
            layers.addAll(loaded.layers)
            rasters.clear()
            val rasterArray = root.optJSONArray("rasters") ?: org.json.JSONArray()
            for (i in 0 until rasterArray.length()) {
                val item = rasterArray.getJSONObject(i)
                fun number(key: String, fallback: Double = Double.NaN): Double =
                    if (item.isNull(key)) fallback else item.optDouble(key, fallback)
                val ramp = item.optJSONArray("customColorRamp")
                val customRamp = if (ramp == null) listOf("#440154", "#3B528B", "#21918C", "#5EC962", "#FDE725")
                    else (0 until ramp.length()).map { ramp.optString(it) }
                rasters.add(GisRasterLayer(
                    id = item.optString("id"),
                    name = item.optString("name", "Raster"),
                    pngPath = item.optString("pngPath"),
                    topLeftLon = item.optDouble("topLeftLon"),
                    topLeftLat = item.optDouble("topLeftLat"),
                    topRightLon = item.optDouble("topRightLon"),
                    topRightLat = item.optDouble("topRightLat"),
                    bottomRightLon = item.optDouble("bottomRightLon"),
                    bottomRightLat = item.optDouble("bottomRightLat"),
                    bottomLeftLon = item.optDouble("bottomLeftLon"),
                    bottomLeftLat = item.optDouble("bottomLeftLat"),
                    visible = item.optBoolean("visible", true),
                    sourcePath = item.optString("sourcePath", ""),
                    renderer = item.optInt("renderer", 0),
                    band = item.optInt("band", 1),
                    redBand = item.optInt("redBand", 1),
                    greenBand = item.optInt("greenBand", 2),
                    blueBand = item.optInt("blueBand", 3),
                    colorRamp = item.optInt("colorRamp", 0),
                    classCount = item.optInt("classCount", 5),
                    reverseRamp = item.optBoolean("reverseRamp", false),
                    rasterMin = number("rasterMin"),
                    rasterMax = number("rasterMax"),
                    renderMaxDimension = item.optInt("renderMaxDimension", 4096),
                    baseDisplayZoom = number("baseDisplayZoom"),
                    isRenderingHigherResolution = false,
                    customColorRamp = customRamp,
                    uniqueValues = (item.optJSONArray("uniqueValues") ?: org.json.JSONArray()).let { values ->
                        (0 until values.length()).map { values.getDouble(it) }
                    },
                    uniqueColors = (item.optJSONArray("uniqueColors") ?: org.json.JSONArray()).let { colors ->
                        (0 until colors.length()).map { colors.getString(it) }
                    },
                    uniqueCounts = (item.optJSONArray("uniqueCounts") ?: org.json.JSONArray()).let { counts ->
                        (0 until counts.length()).map { counts.getLong(it) }
                    }
                ))
            }
            layerOrder.clear()
            val order = root.optJSONArray("layerOrder")
            if (order != null) for (i in 0 until order.length()) layerOrder.add(order.getString(i))
            if (layerOrder.isEmpty()) layerOrder.addAll(loaded.layerOrder)
            active = root.optInt("active", loaded.activeLayer).coerceAtLeast(0)
            selectedLayer = root.optInt("selectedLayer", -1)
            selectedFeature = root.optInt("selectedFeature", -1)
            selectedFeatureIndices.clear()
            root.optJSONArray("selectedFeatureIndices")?.let { items ->
                for (i in 0 until items.length()) selectedFeatureIndices.add(items.getInt(i))
            }
            multiSelectMode = root.optBoolean("multiSelectMode", selectedFeatureIndices.size > 1)
            currentBasemap = root.optString("currentBasemap", currentBasemap)
            currentProjectUri = root.optString("currentProjectUri").takeIf { it.isNotBlank() }?.let { Uri.parse(it) }
            mode = root.optString("mode").takeIf { it.isNotBlank() && it != "null" }
            activeRibbonTab = root.optString("activeRibbonTab", "Map")
            activeEditSubTab = root.optString("activeEditSubTab", "Create")
            sketch.clear()
            root.optJSONArray("sketch")?.let { points ->
                for (i in 0 until points.length()) {
                    val point = points.getJSONArray(i)
                    if (point.length() >= 2) sketch.add(LatLng(point.getDouble(0), point.getDouble(1)))
                }
            }
            undoHistory.clear()
            root.optJSONArray("undoHistory")?.let { items ->
                for (i in 0 until items.length()) undoHistory.addLast(items.getString(i))
            }
            redoHistory.clear()
            root.optJSONArray("redoHistory")?.let { items ->
                for (i in 0 until items.length()) redoHistory.addLast(items.getString(i))
            }
            if (selectedLayer !in layers.indices ||
                selectedFeature !in layers.getOrNull(selectedLayer)?.features.orEmpty().indices) {
                selectedLayer = -1
                selectedFeature = -1
                selectedFeatureIndices.clear()
                multiSelectMode = false
            } else {
                selectedFeatureIndices.retainAll(layers[selectedLayer].features.indices.toSet())
                if (selectedFeature !in selectedFeatureIndices) selectedFeature = selectedFeatureIndices.lastOrNull() ?: -1
                if (selectedFeatureIndices.isEmpty()) multiSelectMode = false
            }
            if (active !in layers.indices && layers.isNotEmpty()) active = 0
            syncLayerOrder()
        }.onFailure {
            android.util.Log.e("aGIS", "Could not restore rotation snapshot", it)
        }
    }

    private fun saveRotationStateToBundle(outState: Bundle) {
        runCatching {
            val camera = map?.cameraPosition ?: restoredCameraPosition
            val target = camera?.target
            val project = GisProject.encode(
                layers, active,
                target?.longitude ?: 90.41,
                target?.latitude ?: 23.81,
                camera?.zoom ?: 6.0,
                layerOrder
            )
            val rasterArray = org.json.JSONArray()
            rasters.forEach { raster ->
                rasterArray.put(JSONObject()
                    .put("id", raster.id).put("name", raster.name).put("pngPath", raster.pngPath)
                    .put("topLeftLon", raster.topLeftLon).put("topLeftLat", raster.topLeftLat)
                    .put("topRightLon", raster.topRightLon).put("topRightLat", raster.topRightLat)
                    .put("bottomRightLon", raster.bottomRightLon).put("bottomRightLat", raster.bottomRightLat)
                    .put("bottomLeftLon", raster.bottomLeftLon).put("bottomLeftLat", raster.bottomLeftLat)
                    .put("visible", raster.visible).put("sourcePath", raster.sourcePath)
                    .put("renderer", raster.renderer).put("band", raster.band)
                    .put("redBand", raster.redBand).put("greenBand", raster.greenBand)
                    .put("blueBand", raster.blueBand).put("colorRamp", raster.colorRamp)
                    .put("classCount", raster.classCount).put("reverseRamp", raster.reverseRamp)
                    .put("rasterMin", if (raster.rasterMin.isFinite()) raster.rasterMin else JSONObject.NULL)
                    .put("rasterMax", if (raster.rasterMax.isFinite()) raster.rasterMax else JSONObject.NULL)
                    .put("renderMaxDimension", raster.renderMaxDimension)
                    .put("baseDisplayZoom", if (raster.baseDisplayZoom.isFinite()) raster.baseDisplayZoom else JSONObject.NULL)
                    .put("customColorRamp", org.json.JSONArray().also { colors -> raster.customColorRamp.forEach { colors.put(it) } })
                .put("uniqueValues", org.json.JSONArray().also { values -> raster.uniqueValues.forEach { values.put(it) } })
                .put("uniqueColors", org.json.JSONArray().also { colors -> raster.uniqueColors.forEach { colors.put(it) } })
                .put("uniqueCounts", org.json.JSONArray().also { counts -> raster.uniqueCounts.forEach { counts.put(it) } })
                )
            }
            val root = JSONObject()
                .put("project", project)
                .put("rasters", rasterArray)
                .put("layerOrder", org.json.JSONArray().also { order -> layerOrder.forEach { order.put(it) } })
                .put("active", active)
                .put("selectedLayer", selectedLayer)
                .put("selectedFeature", selectedFeature)
                .put("selectedFeatureIndices", org.json.JSONArray().also { items -> selectedFeatureIndices.forEach { items.put(it) } })
                .put("multiSelectMode", multiSelectMode)
                .put("currentBasemap", currentBasemap)
                .put("currentProjectUri", currentProjectUri?.toString() ?: "")
                .put("mode", mode ?: "")
                .put("activeRibbonTab", activeRibbonTab)
                .put("activeEditSubTab", activeEditSubTab)
                .put("sketch", org.json.JSONArray().also { points ->
                    sketch.forEach { points.put(org.json.JSONArray().put(it.latitude).put(it.longitude)) }
                })
                .put("undoHistory", org.json.JSONArray().also { items -> undoHistory.forEach { items.put(it) } })
                .put("redoHistory", org.json.JSONArray().also { items -> redoHistory.forEach { items.put(it) } })
            val file = File(cacheDir, "agis-rotation-state.json")
            val temporary = File(cacheDir, "agis-rotation-state.json.tmp")
            temporary.writeText(root.toString())
            if (file.exists()) file.delete()
            if (!temporary.renameTo(file)) temporary.copyTo(file, overwrite = true).also { temporary.delete() }
            outState.putString(AGIS_ROTATION_STATE_FILE_KEY, file.absolutePath)
        }.onFailure {
            android.util.Log.e("aGIS", "Could not save rotation snapshot", it)
        }
    }

'''
    source = replace_once(
        source,
        "    private fun cameraPositionFromBundle(state: Bundle?): CameraPosition? {",
        persistence_methods + "    private fun cameraPositionFromBundle(state: Bundle?): CameraPosition? {",
        "add file-backed rotation state persistence",
    )

# Replace only onConfigurationChanged in the already-injected lifecycle patch.
method_start = source.find("    override fun onConfigurationChanged(newConfig: Configuration) {")
if method_start < 0:
    raise SystemExit("onConfigurationChanged method not found")
method_end = source.find("\n    override fun onStart()", method_start)
if method_end < 0:
    raise SystemExit("onStart boundary after onConfigurationChanged not found")
new_config = '''    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        // MapLibre's GL surface/style can be recreated or left with an empty
        // style after a size/orientation transition. Reapply the active style,
        // restore the camera, then rebuild every visible overlay from models.
        val cameraBeforeResize = map?.cameraPosition ?: restoredCameraPosition
        if (!::workspace.isInitialized) return
        workspace.post {
            workspace.requestLayout()
            if (::mapView.isInitialized) {
                mapView.requestLayout()
                mapView.invalidate()
            }
            val activeMap = map
            if (activeMap == null) {
                if (::contents.isInitialized) refresh()
                return@post
            }
            runCatching {
                activeMap.setStyle(Style.Builder().fromJson(basemapStyle(currentBasemap))) {
                    vectorStyleIds.clear()
                    rasterStyleIds.clear()
                    cameraBeforeResize?.let { position ->
                        if (position.target != null) activeMap.cameraPosition = position
                    }
                    restoredCameraPosition = null
                    render()
                    if (::contents.isInitialized) refresh()
                    mapView.requestLayout()
                    mapView.invalidate()
                    workspace.requestLayout()
                }
            }.onFailure {
                android.util.Log.e("aGIS", "Could not rebuild map style after rotation", it)
                if (::contents.isInitialized) refresh()
            }
        }
    }
'''
source = source[:method_start] + new_config + source[method_end:]

# Save the project snapshot together with the normal MapView/camera state.
source = replace_once(
    source,
    "        if (::mapView.isInitialized) mapView.onSaveInstanceState(outState)",
    "        saveRotationStateToBundle(outState)\n        if (::mapView.isInitialized) mapView.onSaveInstanceState(outState)",
    "save the complete project snapshot during Activity recreation",
)

# Identify is also a map interaction: ignore invisible layers and follow
# the same top-to-bottom stack order as the Contents panel.
identify_patch = '''    private fun identify(point: LatLng) {
        val query = GeometryFactory().createPoint(Coordinate(point.longitude, point.latitude))
        syncLayerOrder()
        val visibleIdentifyStack = layerOrder.asSequence()
            .filter { it.startsWith("V:") }
            .mapNotNull { token ->
                val index = layers.indexOfFirst { it.id == token.substringAfter(':') }
                layers.getOrNull(index)?.takeIf { it.visible }?.let { index to it }
            }
            .flatMap { (layerIndex, layer) ->
                layer.features.mapIndexed { featureIndex, feature ->
                    Triple(layerIndex, featureIndex, feature)
                }.asSequence()
            }
        val hit = visibleIdentifyStack.firstOrNull { (_, _, feature) ->
            runCatching { feature.geometry.distance(query) }.getOrDefault(Double.POSITIVE_INFINITY) < 0.001
        }
        if (hit == null) status.text = "No visible vector feature near ${point.latitude}, ${point.longitude}"
        else {
            val (layerIndex, featureIndex, feature) = hit
            status.text = "${layers[layerIndex].name} • ${feature.attributes}"
            AlertDialog.Builder(this).setTitle("Identify result").setMessage(
                "Layer: ${layers[layerIndex].name}\\nGeometry: ${feature.geometry.geometryType}\\nAttributes:\\n${feature.attributes.entries.joinToString("\\n") { "${it.key}: ${it.value}" }}"
            )
                .setPositiveButton("Edit") { _, _ ->
                    active = layerIndex
                    selectedLayer = layerIndex
                    selectedFeature = featureIndex
                    selectedFeatureIndices.clear()
                    selectedFeatureIndices.add(featureIndex)
                    multiSelectMode = false
                    editFeature(layerIndex, featureIndex)
                }
                .setNegativeButton("Close", null).show()
        }
    }

'''
identify_start = source.find("    private fun identify(point: LatLng) {")
if identify_start < 0:
    raise SystemExit("identify method not found")
identify_end = source.find("\n    private fun selectFeatureAt", identify_start)
if identify_end < 0:
    raise SystemExit("selectFeatureAt boundary after identify not found")
source = source[:identify_start] + identify_patch.rstrip() + source[identify_end:]

# Replace the legacy all-layers hit-test. The Contents stack is top-to-bottom,
# so equal-distance hits prefer the visible layer drawn above the others.
selection_start = source.find("    private fun selectFeatureAt(point: LatLng) {")
if selection_start < 0:
    raise SystemExit("selectFeatureAt method not found")
selection_end = source.find("\n    private fun toggleNavigation()", selection_start)
if selection_end < 0:
    # Compatibility with a source archive that does not include GPS navigation.
    selection_end = source.find("\n    private fun placemarkMenu()", selection_start)
if selection_end < 0:
    raise SystemExit("Function boundary after selectFeatureAt not found; refusing to delete following methods.")
selection_method = '''    private fun selectFeatureAt(point: LatLng) {
        val query = GeometryFactory().createPoint(Coordinate(point.longitude, point.latitude))
        val tolerance = (0.0002 * 2.0.pow(12.0 - (map?.cameraPosition?.zoom ?: 10.0))).coerceIn(0.00004, 0.02)
        syncLayerOrder()
        var best: Triple<Int, Int, Double>? = null
        var bestStackRank = Int.MAX_VALUE
        // Contents is top-to-bottom; hidden layers must never be hit-test targets.
        val visibleStack = layerOrder.mapNotNull { token ->
            if (!token.startsWith("V:")) null
            else layers.indexOfFirst { it.id == token.substringAfter(':') }
                .takeIf { it in layers.indices && layers[it].visible }
        }
        visibleStack.forEachIndexed { stackRank, layerIndex ->
            val layer = layers[layerIndex]
            layer.features.forEachIndexed { featureIndex, feature ->
                val distance = runCatching { feature.geometry.distance(query) }
                    .getOrDefault(Double.POSITIVE_INFINITY)
                if (distance <= tolerance) {
                    val previous = best
                    val sameDistance = previous != null && kotlin.math.abs(distance - previous.third) <= 1e-12
                    val closer = previous == null || distance < previous.third - 1e-12
                    val higherVisibleLayer = sameDistance && stackRank < bestStackRank
                    val laterFeatureInSameLayer = sameDistance &&
                        stackRank == bestStackRank && featureIndex > previous!!.second
                    if (closer || higherVisibleLayer || laterFeatureInSameLayer) {
                        best = Triple(layerIndex, featureIndex, distance)
                        bestStackRank = stackRank
                    }
                }
            }
        }
        val chosen = best
        if (chosen == null) {
            status.text = "No visible vector feature found near the tapped location"
            return
        }
        val hitLayer = chosen.first
        val hitFeature = chosen.second
        if (multiSelectMode && selectedLayer == hitLayer) {
            if (!selectedFeatureIndices.add(hitFeature)) selectedFeatureIndices.remove(hitFeature)
        } else {
            selectedFeatureIndices.clear()
            selectedFeatureIndices.add(hitFeature)
            multiSelectMode = false
        }
        selectedLayer = hitLayer
        active = selectedLayer
        selectedFeature = if (hitFeature in selectedFeatureIndices) hitFeature else selectedFeatureIndices.lastOrNull() ?: -1
        status.text = if (selectedFeature < 0) "No features selected"
            else if (multiSelectMode) "Multi-select • ${selectedFeatureIndices.size} selected"
            else "Selected ${layers[selectedLayer].name} • feature ${selectedFeature + 1}"
        mode = if (editSessionActive) "Select" else null
        render()
    }
'''
source = source[:selection_start] + selection_method + source[selection_end:]

# A hidden layer cannot keep drawing its selected-feature highlight.
# The earlier multi-select patch wraps selected rendering in this guard.
old_selected_guard = "if (selectedLayer in layers.indices && validSelectedFeatureIndices.isNotEmpty()) {"
new_selected_guard = "if (selectedLayer in layers.indices && layers[selectedLayer].visible && validSelectedFeatureIndices.isNotEmpty()) {"
if old_selected_guard in source:
    source = source.replace(old_selected_guard, new_selected_guard, 1)
elif new_selected_guard not in source:
    # Fallback for older source archives without multi-select's selected-index list.
    old_single_guard = "if (selectedLayer in layers.indices && selectedFeature in layers[selectedLayer].features.indices) {"
    new_single_guard = "if (selectedLayer in layers.indices && layers[selectedLayer].visible && selectedFeature in layers[selectedLayer].features.indices) {"
    if old_single_guard in source:
        source = source.replace(old_single_guard, new_single_guard, 1)
    elif new_single_guard not in source:
        raise SystemExit("Could not locate selected-feature render guard to apply visibility filter.")

checks = {
    "rotation style rebuild": "activeMap.setStyle(Style.Builder().fromJson(basemapStyle(currentBasemap)))",
    "rotation overlays re-render": "render()\n                    if (::contents.isInitialized) refresh()",
    "file-backed project snapshot": "saveRotationStateToBundle(outState)",
    "restores vector and raster data": "restoreRotationStateFromBundle(savedInstanceState)",
    "selection checks visibility": "layers[it].visible",
    "multi-select map state synchronized": "selectedFeatureIndices.add(hitFeature)",
    "Identify selection sync": "selectedFeatureIndices.add(featureIndex)",
    "multi-select survives saved state": "selectedFeatureIndices.forEach { items.put(it) }",
    "Identify checks visibility": "val visibleIdentifyStack = layerOrder.asSequence()",
    "selection follows Contents draw order": "val visibleStack = layerOrder.mapNotNull",
    "hidden selection highlight suppressed": "layers[selectedLayer].visible && validSelectedFeatureIndices.isNotEmpty()",
    "hidden layers excluded status": "No visible vector feature found",
    "navigation start method preserved": "private fun startNavigation()",
    "navigation stop method preserved": "private fun stopNavigation()",
    "navigation readout preserved": "private fun updateNavigationReadout()",
    "navigation camera follow preserved": "private fun followNavigationCamera()",
}
missing = [label for label, marker in checks.items() if marker not in source]
if missing:
    raise SystemExit("Rotation/selection regression validation failed: " + ", ".join(missing))

MAIN.write_text(source, encoding="utf-8")
print("MapLibre rotation redraw, project-state fallback, and visible-only feature selection applied.")
