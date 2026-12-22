#!/usr/bin/env python3
"""Integrate GRASS tools into the extracted aGIS Android source tree."""
from pathlib import Path
import shutil

ROOT = Path("agis14/app/src/main")
MAIN = ROOT / "java/com/agis/app/MainActivity.kt"
ENGINE = ROOT / "java/com/agis/app/PythonEngine.kt"
MANAGER_SRC = Path("feature-patches/GrassRuntimeManager.kt")
BACKEND_SRC = Path("feature-patches/grass_backend.py")

TOOLS = [
    ("Hydrology (GRASS)", "GRASS • Fill Sinks (D8)", "Fill DEM artifacts; do not automatically remove genuine wetland depressions."),
    ("Hydrology (GRASS)", "GRASS • Flow Direction (D8)", "Create D8 flow directions encoded as AGNPS clockwise codes 1–8."),
    ("Hydrology (GRASS)", "GRASS • Flow Accumulation (MFD)", "Calculate multiple-flow-direction contributing area with GRASS r.watershed."),
    ("Hydrology (GRASS)", "GRASS • Stream Extraction", "Extract a raster stream network from DEM and contributing-area threshold."),
    ("Hydrology (GRASS)", "GRASS • Topographic Wetness Index (TWI)", "Calculate the GRASS topographic convergence/wetness index."),
    ("Hydrology (GRASS)", "GRASS • Watershed Basins", "Delineate exterior catchment basins using the GRASS MFD watershed algorithm."),
    ("Terrain (GRASS)", "GRASS • Slope", "Generate Horn-method slope in degrees or percent rise."),
    ("Terrain (GRASS)", "GRASS • Aspect", "Generate aspect in compass azimuth degrees clockwise from north."),
    ("Terrain (GRASS)", "GRASS • Curvature", "Calculate profile or tangential terrain curvature."),
    ("Terrain (GRASS)", "GRASS • Hillshade", "Generate hillshade with selectable sun altitude, azimuth and vertical scale."),
    ("Terrain (GRASS)", "GRASS • Geomorphons", "Classify 10 geomorphic landform types from multi-directional line-of-sight patterns."),
    ("Terrain (GRASS)", "GRASS • Local Relief", "Calculate local elevation range within a moving neighbourhood."),
    ("Raster Analysis (GRASS)", "GRASS • Focal Statistics", "Run GRASS neighbourhood statistics: average, median, min, max, range, sum or standard deviation."),
    ("Raster Analysis (GRASS)", "GRASS • Raster Calculator", "Evaluate GRASS raster map algebra expressions against the selected raster as dem."),
    ("Raster Analysis (GRASS)", "GRASS • Resample Statistics", "Resample to a new cell size using aggregated raster statistics."),
]


def replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    return text.replace(old, new, 1)


def main():
    for path in (MAIN, ENGINE, MANAGER_SRC, BACKEND_SRC):
        if not path.is_file():
            raise SystemExit("Required source file missing: " + str(path))

    manager_file = ROOT / "java/com/agis/app/GrassRuntimeManager.kt"
    backend_file = ROOT / "python/grass_backend.py"
    manager_file.parent.mkdir(parents=True, exist_ok=True)
    backend_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(MANAGER_SRC, manager_file)
    shutil.copyfile(BACKEND_SRC, backend_file)

    main_text = MAIN.read_text(encoding="utf-8")
    catalog_anchor = '        Triple("Spatial Analyst", "Fill", "Fill DEM sinks using Priority-Flood hydrology."),\n'
    catalog_rows = "".join(
        f'        Triple("{cat}", "{name}", "{desc}"),\n' for cat, name, desc in TOOLS
    )
    if "GRASS • Fill Sinks (D8)" not in main_text:
        main_text = replace_once(main_text, catalog_anchor, catalog_rows + catalog_anchor, "tool catalog")

    old_rasters = '''        val rasterTools = setOf("Fill", "Flow Direction", "Flow Accumulation", "Watershed", "Stream Order",
            "Distance Accumulation", "Cost Distance", "Focal Statistics", "Block Statistics", "Viewshed",
            "Line of Sight", "Zonal Statistics", "Raster To Point", "Raster To Polyline", "Weighted Overlay")
'''
    new_rasters = '''        val grassRasterTools = setOf(
            "GRASS • Fill Sinks (D8)", "GRASS • Flow Direction (D8)", "GRASS • Flow Accumulation (MFD)",
            "GRASS • Stream Extraction", "GRASS • Topographic Wetness Index (TWI)", "GRASS • Watershed Basins",
            "GRASS • Slope", "GRASS • Aspect", "GRASS • Curvature", "GRASS • Hillshade",
            "GRASS • Geomorphons", "GRASS • Local Relief", "GRASS • Focal Statistics",
            "GRASS • Raster Calculator", "GRASS • Resample Statistics")
        val rasterTools = setOf("Fill", "Flow Direction", "Flow Accumulation", "Watershed", "Stream Order",
            "Distance Accumulation", "Cost Distance", "Focal Statistics", "Block Statistics", "Viewshed",
            "Line of Sight", "Zonal Statistics", "Raster To Point", "Raster To Polyline", "Weighted Overlay") + grassRasterTools
'''
    if "val grassRasterTools" not in main_text:
        main_text = replace_once(main_text, old_rasters, new_rasters, "raster tool selector")

    old_vector = '''        val needsVector = toolName !in setOf("Fill", "Flow Direction", "Flow Accumulation", "Watershed",
            "Stream Order", "Distance Accumulation", "Cost Distance", "Focal Statistics",
            "Block Statistics", "Viewshed", "Line of Sight", "Raster To Point", "Raster To Polyline")
'''
    new_vector = '''        val needsVector = toolName !in (setOf("Fill", "Flow Direction", "Flow Accumulation", "Watershed",
            "Stream Order", "Distance Accumulation", "Cost Distance", "Focal Statistics",
            "Block Statistics", "Viewshed", "Line of Sight", "Raster To Point", "Raster To Polyline") + grassRasterTools)
'''
    if new_vector not in main_text:
        main_text = replace_once(main_text, old_vector, new_vector, "vector input requirement")

    old_hints = '            "Focal Statistics", "Block Statistics" -> "stat=mean; window=3"\n'
    new_hints = '''            "Focal Statistics", "Block Statistics" -> "stat=mean; window=3"
            "GRASS • Fill Sinks (D8)" -> "format=agnps (agnps, grass or answers)"
            "GRASS • Flow Direction (D8)" -> "format=agnps"
            "GRASS • Flow Accumulation (MFD)" -> "convergence=5; memory=256; disk_memory=true"
            "GRASS • Stream Extraction" -> "threshold=1000; stream_length=10; mexp=0; d8cut=0; memory=256"
            "GRASS • Topographic Wetness Index (TWI)" -> "convergence=5; memory=256; disk_memory=true"
            "GRASS • Watershed Basins" -> "threshold=1000; convergence=5; memory=256; disk_memory=true"
            "GRASS • Slope" -> "format=degrees (or percent); zscale=1"
            "GRASS • Aspect" -> "zscale=1"
            "GRASS • Curvature" -> "measure=profile (or tangential); zscale=1"
            "GRASS • Hillshade" -> "altitude=45; azimuth=315; zscale=1; scale=1"
            "GRASS • Geomorphons" -> "search=300; skip=0; flat=1; dist=0; distance_unit=meters; memory=256"
            "GRASS • Local Relief" -> "size=9; method=range"
            "GRASS • Focal Statistics" -> "method=average; size=3"
            "GRASS • Raster Calculator" -> "expression=dem * 0.3048"
            "GRASS • Resample Statistics" -> "resolution=30 (projected map units); method=average; weighted=true"
'''
    if '"GRASS • Fill Sinks (D8)" ->' not in main_text:
        main_text = replace_once(main_text, old_hints, new_hints, "GRASS parameter hints")

    old_info = '            text = "Use semicolon-separated key=value pairs. Coordinate parameters are longitude/latitude; point layers are transformed to the selected network CRS. Network lines must be noded at junctions. Raster outputs keep the source grid and CRS."'
    new_info = '            text = if (toolName.startsWith("GRASS •")) "GRASS GIS 8.6 native ARM64 engine. Outputs preserve the input CRS. Fill sinks only when they are DEM artifacts; genuine wetlands/depressions may be meaningful." else "Use semicolon-separated key=value pairs. Coordinate parameters are longitude/latitude; point layers are transformed to the selected network CRS. Network lines must be noded at junctions. Raster outputs keep the source grid and CRS."'
    if new_info not in main_text:
        main_text = replace_once(main_text, old_info, new_info, "parameter help text")

    old_call = '''                        PythonEngine.advancedTool(this, toolName, inputJson, secondJson,
                            advancedRasterPath, secondRaster?.sourcePath ?: "", opts.toString(), output.absolutePath)
'''
    new_call = '''                        if (toolName.startsWith("GRASS •")) {
                            PythonEngine.grassTool(this, toolName, advancedRasterPath, opts.toString(), output.absolutePath)
                        } else {
                            PythonEngine.advancedTool(this, toolName, inputJson, secondJson,
                                advancedRasterPath, secondRaster?.sourcePath ?: "", opts.toString(), output.absolutePath)
                        }
'''
    if new_call not in main_text:
        main_text = replace_once(main_text, old_call, new_call, "GRASS execution dispatch")
    MAIN.write_text(main_text, encoding="utf-8")

    engine_text = ENGINE.read_text(encoding="utf-8")
    anchor = '    data class PythonRunResult(val output: String, val plotPath: String?)\n'
    method = '''    /** Run a native GRASS GIS raster tool using the app-private runtime. */
    fun grassTool(context: Context, tool: String, rasterPath: String, optionsJson: String, outputPath: String): String {
        start(context)
        val runtimeRoot = GrassRuntimeManager.ensureInstalled(context)
        return Python.getInstance().getModule("grass_backend").callAttr(
            "run_grass_tool", tool, rasterPath, optionsJson, outputPath,
            runtimeRoot, context.applicationInfo.nativeLibraryDir
        ).toString()
    }

'''
    if "fun grassTool(context: Context" not in engine_text:
        engine_text = replace_once(engine_text, anchor, method + anchor, "PythonEngine bridge")
    ENGINE.write_text(engine_text, encoding="utf-8")

    patched_main = MAIN.read_text(encoding="utf-8")
    patched_backend = backend_file.read_text(encoding="utf-8")
    for _, name, _ in TOOLS:
        if name not in patched_main:
            raise SystemExit("GRASS tool missing from catalogue: " + name)
    if "def run_grass_tool(" not in patched_backend:
        raise SystemExit("GRASS Python backend entry point missing")
    print("Integrated 15 GRASS GIS hydrology, terrain and raster analysis tools.")


if __name__ == "__main__":
    main()
