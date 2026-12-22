from pathlib import Path

path = Path("agis14/app/src/main/python/agis_runtime.py")
src = path.read_text(encoding="utf-8")
if "import math\\n" not in src and "import json\\n" in src:\n    src = src.replace("import json\\n", "import json\\nimport math\\n", 1)\nanchor = '''    source_path = os.path.join(output_dir, "source.geojson")
    with open(source_path, "w", encoding="utf-8") as f:
        f.write(geojson_text)
'''
replacement = r'''    # OGR's GeoJSON reader can represent GeometryCollections, but the
    # Shapefile translator cannot safely write mixed collection geometries.
    # Normalize each collection to its highest-dimensional family first.
    payload = json.loads(geojson_text)

    def _flatten_export_geometry(geometry, leaves):
        if not geometry:
            return
        kind = geometry.get("type")
        coords = geometry.get("coordinates")
        if kind == "GeometryCollection":
            for child in geometry.get("geometries", []):
                _flatten_export_geometry(child, leaves)
        elif kind == "MultiPolygon":
            for part in coords or []:
                leaves.append({"type": "Polygon", "coordinates": part})
        elif kind == "MultiLineString":
            for part in coords or []:
                leaves.append({"type": "LineString", "coordinates": part})
        elif kind == "MultiPoint":
            for part in coords or []:
                leaves.append({"type": "Point", "coordinates": part})
        elif kind in ("Polygon", "LineString", "Point"):
            leaves.append(geometry)

    def _normalize_export_collection(geometry):
        if not geometry or geometry.get("type") != "GeometryCollection":
            return geometry
        leaves = []
        _flatten_export_geometry(geometry, leaves)
        if not leaves:
            return None
        dimensions = {"Point": 0, "LineString": 1, "Polygon": 2}
        wanted = max(dimensions[item["type"]] for item in leaves)
        selected = [item for item in leaves if dimensions[item["type"]] == wanted]
        if wanted == 2:
            if len(selected) == 1:
                return selected[0]
            return {"type": "MultiPolygon", "coordinates": [item["coordinates"] for item in selected]}
        if wanted == 1:
            if len(selected) == 1:
                return selected[0]
            return {"type": "MultiLineString", "coordinates": [item["coordinates"] for item in selected]}
        if len(selected) == 1:
            return selected[0]
        return {"type": "MultiPoint", "coordinates": [item["coordinates"] for item in selected]}

    features = payload.get("features", [])
    cleaned = []
    for feature in features:
        geometry = feature.get("geometry")
        if geometry and geometry.get("type") == "GeometryCollection":
            feature["geometry"] = _normalize_export_collection(geometry)
        if feature.get("geometry"):
            cleaned.append(feature)
    payload["features"] = cleaned
    geojson_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    source_path = os.path.join(output_dir, "source.geojson")
    with open(source_path, "w", encoding="utf-8") as f:
        f.write(geojson_text)
'''
if src.count(anchor) != 1:
    raise SystemExit("Could not locate export_vector_geojson source write block")
src = src.replace(anchor, replacement, 1)
if "_normalize_export_collection" not in src:
    raise SystemExit("GeoJSON collection export normalization check failed")
path.write_text(src, encoding="utf-8")
print("Added GeometryCollection normalization before GDAL/OGR Shapefile and FileGDB translation.")
