from pathlib import Path

path = Path("agis14/app/src/main/python/agis_runtime.py")
src = path.read_text(encoding="utf-8")

# Keep imports at module scope. The original runtime imports json locally.
if "import json\n" not in src or "import math\n" not in src:
    src = src.replace("import platform\n", "import json\nimport math\nimport platform\n", 1)

helpers = r'''
def _agis_finite_position(value):
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    try:
        x, y = float(value[0]), float(value[1])
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(x) or not math.isfinite(y):
        return None
    return [x, y]


def _agis_clean_nested(value):
    if not isinstance(value, (list, tuple)):
        return None
    position = _agis_finite_position(value)
    if position is not None:
        return position
    return [item for item in (_agis_clean_nested(v) for v in value) if item is not None]


def _agis_clean_ring(ring):
    points = _agis_clean_nested(ring)
    if not isinstance(points, list):
        return None
    points = [p for p in points if isinstance(p, list) and len(p) == 2]
    if len(points) < 3:
        return None
    if points[0] != points[-1]:
        points.append(points[0])
    if len(points) < 4 or len({(p[0], p[1]) for p in points[:-1]}) < 3:
        return None
    return points


def _agis_clean_geometry(geometry):
    if not isinstance(geometry, dict):
        return None
    kind = geometry.get("type")
    coordinates = geometry.get("coordinates")
    if kind == "GeometryCollection":
        parts = [_agis_clean_geometry(g) for g in geometry.get("geometries", [])]
        parts = [g for g in parts if g]
        return {"type": kind, "geometries": parts} if parts else None
    if kind == "Point":
        point = _agis_finite_position(coordinates)
        return {"type": kind, "coordinates": point} if point else None
    if kind == "MultiPoint":
        points = _agis_clean_nested(coordinates)
        points = [p for p in points if isinstance(p, list) and len(p) == 2]
        return {"type": kind, "coordinates": points} if points else None
    if kind == "LineString":
        points = _agis_clean_nested(coordinates)
        points = [p for p in points if isinstance(p, list) and len(p) == 2]
        return {"type": kind, "coordinates": points} if len(points) >= 2 else None
    if kind == "MultiLineString":
        lines = [_agis_clean_geometry({"type": "LineString", "coordinates": line}) for line in (coordinates or [])]
        lines = [line["coordinates"] for line in lines if line]
        return {"type": kind, "coordinates": lines} if lines else None
    if kind == "Polygon":
        rings = [_agis_clean_ring(ring) for ring in (coordinates or [])]
        rings = [ring for ring in rings if ring]
        return {"type": kind, "coordinates": rings} if rings else None
    if kind == "MultiPolygon":
        polygons = [_agis_clean_geometry({"type": "Polygon", "coordinates": polygon}) for polygon in (coordinates or [])]
        polygons = [polygon["coordinates"] for polygon in polygons if polygon]
        return {"type": kind, "coordinates": polygons} if polygons else None
    return None


def _agis_flatten_geometry(geometry, leaves):
    if not geometry:
        return
    kind = geometry["type"]
    if kind == "GeometryCollection":
        for child in geometry.get("geometries", []):
            _agis_flatten_geometry(child, leaves)
    elif kind == "MultiPolygon":
        leaves.extend({"type": "Polygon", "coordinates": p} for p in geometry["coordinates"])
    elif kind == "MultiLineString":
        leaves.extend({"type": "LineString", "coordinates": p} for p in geometry["coordinates"])
    elif kind == "MultiPoint":
        leaves.extend({"type": "Point", "coordinates": p} for p in geometry["coordinates"])
    else:
        leaves.append(geometry)


def _agis_normalize_export_geojson(geojson_text):
    payload = json.loads(geojson_text)
    dimensions = {"Point": 0, "MultiPoint": 0, "LineString": 1, "MultiLineString": 1,
                  "Polygon": 2, "MultiPolygon": 2}
    cleaned_features = []
    for feature in payload.get("features", []):
        geometry = _agis_clean_geometry(feature.get("geometry"))
        leaves = []
        _agis_flatten_geometry(geometry, leaves)
        if not leaves:
            continue
        dimension = max(dimensions[g["type"]] for g in leaves)
        selected = [g for g in leaves if dimensions[g["type"]] == dimension]
        family = {0: "MultiPoint", 1: "MultiLineString", 2: "MultiPolygon"}[dimension]
        if dimension == 0:
            parts = [p for g in selected for p in (g["coordinates"] if g["type"] == "MultiPoint" else [g["coordinates"]])]
        elif dimension == 1:
            parts = [p for g in selected for p in (g["coordinates"] if g["type"] == "MultiLineString" else [g["coordinates"]])]
        else:
            parts = [p for g in selected for p in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]])]
        copied = dict(feature)
        copied["geometry"] = {"type": family, "coordinates": parts}
        cleaned_features.append(copied)

    families = {feature["geometry"]["type"] for feature in cleaned_features}
    if len(families) > 1:
        raise ValueError("Shapefile requires one geometry family. Export point, line and polygon layers separately.")
    if not cleaned_features:
        raise ValueError("No valid finite geometries remain after geometry repair.")
    payload["features"] = cleaned_features
    return json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":"))

'''

if "_agis_normalize_export_geojson" not in src:
    marker = "def export_vector_geojson("
    if src.count(marker) != 1:
        raise SystemExit("Could not locate export_vector_geojson function")
    src = src.replace(marker, helpers + marker, 1)

anchor = '''    source_path = os.path.join(output_dir, "source.geojson")
    with open(source_path, "w", encoding="utf-8") as f:
        f.write(geojson_text)
'''
replacement = '''    geojson_text = _agis_normalize_export_geojson(geojson_text)
    source_path = os.path.join(output_dir, "source.geojson")
    with open(source_path, "w", encoding="utf-8") as f:
        f.write(geojson_text)
'''
if src.count(anchor) != 1:
    raise SystemExit("Could not locate export_vector_geojson source write block")
src = src.replace(anchor, replacement, 1)
path.write_text(src, encoding="utf-8")
print("Added module-level finite-coordinate validation and homogeneous geometry normalization before OGR translation.")
