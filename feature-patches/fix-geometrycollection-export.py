from pathlib import Path
path = Path("agis14/app/src/main/java/com/agis/app/GisModels.kt")
src = path.read_text(encoding="utf-8")
old = '''        fun appendGeometry(geometry: Geometry) {
            out.append("{\\"type\\":").append(JSONObject.quote(geometry.geometryType))
                .append(",\\"coordinates\\":")
            when (geometry) {
'''
new = '''        fun appendGeometry(geometry: Geometry) {
            out.append("{\\"type\\":").append(JSONObject.quote(geometry.geometryType))
            if (geometry is GeometryCollection &&
                geometry !is MultiPoint && geometry !is MultiLineString && geometry !is MultiPolygon) {
                out.append(",\\"geometries\\":[")
                for (i in 0 until geometry.numGeometries) {
                    if (i > 0) out.append(',')
                    appendGeometry(geometry.getGeometryN(i))
                }
                out.append("]}")
                return
            }
            out.append(",\\"coordinates\\":")
            when (geometry) {
'''
if old not in src: raise SystemExit("Could not find appendGeometry")
src = src.replace(old, new, 1)
old = '''            "MultiPolygon"->gf.createMultiPolygon(Array(a!!.length()){poly(a.getJSONArray(it))})
            else->error("Unsupported geometry $t")
'''
new = '''            "MultiPolygon"->gf.createMultiPolygon(Array(a!!.length()){poly(a.getJSONArray(it))})
            "GeometryCollection"->{
                val geometries=o.getJSONArray("geometries")
                gf.createGeometryCollection(Array(geometries.length()){readGeometry(geometries.getJSONObject(it))})
            }
            else->error("Unsupported geometry $t")
'''
if old not in src: raise SystemExit("Could not find readGeometry switch")
src = src.replace(old, new, 1)
old = '''            is MultiPolygon->JSONObject().put("type","MultiPolygon").put("coordinates",JSONArray().also{a->(0 until g.numGeometries).forEach{a.put(writeGeometry(g.getGeometryN(it)).getJSONArray("coordinates"))}})
            else->error("Unsupported export \${g.geometryType}")
'''
new = '''            is MultiPolygon->JSONObject().put("type","MultiPolygon").put("coordinates",JSONArray().also{a->(0 until g.numGeometries).forEach{a.put(writeGeometry(g.getGeometryN(it)).getJSONArray("coordinates"))}})
            is GeometryCollection->JSONObject().put("type","GeometryCollection").put("geometries",JSONArray().also{a->(0 until g.numGeometries).forEach{a.put(writeGeometry(g.getGeometryN(it)))}})
            else->error("Unsupported export \${g.geometryType}")
'''
if old not in src: raise SystemExit("Could not find writeGeometry switch")
src = src.replace(old, new, 1)
path.write_text(src, encoding="utf-8")
print("Added recursive GeoJSON GeometryCollection encode/decode support.")
