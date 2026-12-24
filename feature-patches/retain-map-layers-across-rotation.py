#!/usr/bin/env python3
"""Retain aGIS layer/project state across Activity recreation and device rotation."""

from pathlib import Path

MAIN = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = MAIN.read_text(encoding="utf-8")

if "override fun onRetainNonConfigurationInstance()" in source:
    print("Rotation state retention patch already present.")
    raise SystemExit(0)

def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one source match, found {count}")
    return text.replace(old, new, 1)

if "private data class MainActivityRetainedState(" not in source:
    source = replace_once(
        source,
        "class MainActivity : Activity() {",
        '''private data class MainActivityRetainedState(
    val layers: List<GisLayer>,
    val rasters: List<GisRasterLayer>,
    val layerOrder: List<String>,
    val active: Int,
    val selectedLayer: Int,
    val selectedFeature: Int,
    val selectedFeatureIndices: Set<Int>,
    val multiSelectMode: Boolean,
    val currentBasemap: String,
    val currentProjectUri: Uri?,
    val mode: String?,
    val sketch: List<LatLng>,
    val undoHistory: List<String>,
    val redoHistory: List<String>,
    val activeRibbonTab: String,
    val activeEditSubTab: String,
    val cameraPosition: CameraPosition?
)

private const val AGIS_STATE_CAMERA_LAT = "agis.rotation.camera.latitude"
private const val AGIS_STATE_CAMERA_LON = "agis.rotation.camera.longitude"
private const val AGIS_STATE_CAMERA_ZOOM = "agis.rotation.camera.zoom"
private const val AGIS_STATE_CAMERA_BEARING = "agis.rotation.camera.bearing"
private const val AGIS_STATE_CAMERA_TILT = "agis.rotation.camera.tilt"

class MainActivity : Activity() {''',
        "add retained state container",
    )

if "import android.content.res.Configuration" not in source:
    source = replace_once(
        source,
        "import android.content.Intent",
        "import android.content.Intent\nimport android.content.res.Configuration",
        "Configuration import",
    )

if "private var restoredCameraPosition: CameraPosition? = null" not in source:
    source = replace_once(
        source,
        'private var currentBasemap = "Satellite imagery"',
        'private var currentBasemap = "Satellite imagery"\n    private var restoredCameraPosition: CameraPosition? = null',
        "camera restoration field",
    )

restore_block = '''        val retainedState = lastNonConfigurationInstance as? MainActivityRetainedState
        if (retainedState != null) {
            // Keep the same model instances so geometry, feature attributes,
            // raster previews, visibility, renderers and symbology survive rotation.
            layers.addAll(retainedState.layers)
            rasters.addAll(retainedState.rasters)
            layerOrder.addAll(retainedState.layerOrder)
            active = retainedState.active.coerceAtLeast(0)
            selectedLayer = retainedState.selectedLayer
            selectedFeature = retainedState.selectedFeature
            selectedFeatureIndices.clear()
            selectedFeatureIndices.addAll(retainedState.selectedFeatureIndices)
            multiSelectMode = retainedState.multiSelectMode
            currentBasemap = retainedState.currentBasemap
            currentProjectUri = retainedState.currentProjectUri
            mode = retainedState.mode
            sketch.addAll(retainedState.sketch)
            undoHistory.addAll(retainedState.undoHistory)
            redoHistory.addAll(retainedState.redoHistory)
            activeRibbonTab = retainedState.activeRibbonTab
            activeEditSubTab = retainedState.activeEditSubTab
            restoredCameraPosition = retainedState.cameraPosition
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
        } else {
            restoredCameraPosition = cameraPositionFromBundle(savedInstanceState)
        }
'''
if "val retainedState = lastNonConfigurationInstance as? MainActivityRetainedState" not in source:
    source = replace_once(
        source,
        "        super.onCreate(savedInstanceState)\n",
        "        super.onCreate(savedInstanceState)\n" + restore_block,
        "restore retained state during onCreate",
    )

source = replace_once(
    source,
    "pendingExternalRaster = if (intent?.action == Intent.ACTION_SEND) intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM) else null",
    "pendingExternalRaster = if (retainedState == null && intent?.action == Intent.ACTION_SEND) intent.getParcelableExtra<Uri>(Intent.EXTRA_STREAM) else null",
    "avoid re-importing shared raster after rotation",
)

source = replace_once(
    source,
    'm.setStyle(Style.Builder().fromJson(basemapStyle("Satellite imagery"))) {',
    'm.setStyle(Style.Builder().fromJson(basemapStyle(currentBasemap))) {',
    "restore selected basemap",
)

source = replace_once(
    source,
    'm.cameraPosition = CameraPosition.Builder().target(LatLng(23.81, 90.41)).zoom(6.0).build()',
    '''restoredCameraPosition?.let { m.cameraPosition = it } ?: run {
                    // MapView has its own saved state; use the initial extent only
                    // for a genuinely new project/activity with no saved state.
                    if (savedInstanceState == null) {
                        m.cameraPosition = CameraPosition.Builder().target(LatLng(23.81, 90.41)).zoom(6.0).build()
                    }
                }
                restoredCameraPosition = null''',
    "restore previous map camera instead of resetting extent",
)

source = replace_once(
    source,
    '        showRibbonTab("Map")',
    '        showRibbonTab(activeRibbonTab)',
    "restore selected ribbon tab",
)

lifecycle_block = '''    private fun cameraPositionFromBundle(state: Bundle?): CameraPosition? {
        if (state == null || !state.containsKey(AGIS_STATE_CAMERA_LAT) ||
            !state.containsKey(AGIS_STATE_CAMERA_LON) ||
            !state.containsKey(AGIS_STATE_CAMERA_ZOOM)) return null
        return runCatching {
            CameraPosition.Builder()
                .target(LatLng(
                    state.getDouble(AGIS_STATE_CAMERA_LAT),
                    state.getDouble(AGIS_STATE_CAMERA_LON)
                ))
                .zoom(state.getDouble(AGIS_STATE_CAMERA_ZOOM))
                .bearing(state.getDouble(AGIS_STATE_CAMERA_BEARING, 0.0))
                .tilt(state.getDouble(AGIS_STATE_CAMERA_TILT, 0.0))
                .build()
        }.getOrNull()
    }

    override fun onRetainNonConfigurationInstance(): Any {
        return MainActivityRetainedState(
            layers = layers.toList(),
            rasters = rasters.toList(),
            layerOrder = layerOrder.toList(),
            active = active,
            selectedLayer = selectedLayer,
            selectedFeature = selectedFeature,
            selectedFeatureIndices = selectedFeatureIndices.toSet(),
            multiSelectMode = multiSelectMode,
            currentBasemap = currentBasemap,
            currentProjectUri = currentProjectUri,
            mode = mode,
            sketch = sketch.toList(),
            undoHistory = undoHistory.toList(),
            redoHistory = redoHistory.toList(),
            activeRibbonTab = activeRibbonTab,
            activeEditSubTab = activeEditSubTab,
            cameraPosition = map?.cameraPosition ?: restoredCameraPosition
        )
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        val camera = map?.cameraPosition ?: restoredCameraPosition
        camera?.let { position ->
            position.target?.let { target ->
                outState.putDouble(AGIS_STATE_CAMERA_LAT, target.latitude)
                outState.putDouble(AGIS_STATE_CAMERA_LON, target.longitude)
                outState.putDouble(AGIS_STATE_CAMERA_ZOOM, position.zoom)
                outState.putDouble(AGIS_STATE_CAMERA_BEARING, position.bearing)
                outState.putDouble(AGIS_STATE_CAMERA_TILT, position.tilt)
            }
        }
        if (::mapView.isInitialized) mapView.onSaveInstanceState(outState)
    }

    override fun onConfigurationChanged(newConfig: Configuration) {
        super.onConfigurationChanged(newConfig)
        // The manifest handles orientation/screen-size changes without
        // recreating the Activity. Rebuild Contents from the still-live models
        // and ask the workspace/map to measure again; never clear layer data.
        if (::workspace.isInitialized) workspace.requestLayout()
        if (::mapView.isInitialized) mapView.requestLayout()
        if (::contents.isInitialized) refresh()
    }

'''
if "override fun onRetainNonConfigurationInstance()" not in source:
    source = replace_once(
        source,
        "    override fun onStart() { super.onStart(); mapView.onStart() }",
        lifecycle_block + "    override fun onStart() { super.onStart(); mapView.onStart() }",
        "add rotation lifecycle retention and restoration",
    )

required = [
    "MainActivityRetainedState",
    "lastNonConfigurationInstance",
    "layers.addAll(retainedState.layers)",
    "rasters.addAll(retainedState.rasters)",
    "layerOrder.addAll(retainedState.layerOrder)",
    "override fun onRetainNonConfigurationInstance()",
    "mapView.onSaveInstanceState(outState)",
    "override fun onConfigurationChanged(newConfig: Configuration)",
    "basemapStyle(currentBasemap)",
    "showRibbonTab(activeRibbonTab)",
]
missing = [marker for marker in required if marker not in source]
if missing:
    raise SystemExit("Rotation regression validation failed; missing: " + ", ".join(missing))

MAIN.write_text(source, encoding="utf-8")
print("Rotation state retention patch applied and source invariants verified.")
