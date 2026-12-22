from pathlib import Path

PATH = Path("agis14/app/src/main/java/com/agis/app/VectorAnalysis.kt")
src = PATH.read_text(encoding="utf-8")

def replace_method(source, signature, replacement, label):
    start = source.find(signature)
    if start < 0:
        raise SystemExit(label + ": method not found: " + signature)
    next_method = source.find("\n    fun ", start + len(signature))
    next_private = source.find("\n    private fun ", start + len(signature))
    candidates = [p for p in (next_method, next_private) if p >= 0]
    end = min(candidates) if candidates else source.rfind("\n}")
    if end < 0:
        raise SystemExit(label + ": method boundary not found")
    return source[:start] + replacement.rstrip() + "\n" + source[end:]

helpers = r'''    // Overlay operations use a declared geometry dimension. JTS may return a
    // GeometryCollection when polygon boundaries only touch or inputs contain
    // mixed dimensional parts. OGR Shapefile/FileGDB output needs a stable family.
    private fun layerDimension(layer: GisLayer): Int {
        val type = layer.geometryType.lowercase()
        if (type.contains("polygon")) return 2
        if (type.contains("line")) return 1
        if (type.contains("point")) return 0
        return layer.features.flatMap { feature ->
            leafGeometries(feature.geometry).map { it.dimension }
        }.maxOrNull() ?: 2
    }

    private fun leafGeometries(geometry: Geometry): List<Geometry> {
        if (geometry.isEmpty) return emptyList()
        if (geometry is GeometryCollection) {
            val result = mutableListOf<Geometry>()
            for (i in 0 until geometry.numGeometries) {
                result.addAll(leafGeometries(geometry.getGeometryN(i)))
            }
            return result
        }
        return listOf(geometry)
    }

    private fun geometryForDimension(geometry: Geometry, dimension: Int): Geometry? {
        val parts = leafGeometries(geometry).filter { it.dimension == dimension && !it.isEmpty }
        if (parts.isEmpty()) return null
        val factory = geometry.factory
        return when (dimension) {
            2 -> factory.createMultiPolygon(parts.mapNotNull { it as? Polygon }.toTypedArray())
            1 -> factory.createMultiLineString(parts.mapNotNull { it as? LineString }.toTypedArray())
            0 -> factory.createMultiPoint(parts.mapNotNull { it as? Point }.toTypedArray())
            else -> null
        }?.takeUnless { it.isEmpty }
    }

    private fun repairedForOverlay(geometry: Geometry): Geometry {
        if (geometry.isEmpty) return geometry
        return if (geometry.dimension == 2) {
            runCatching { if (geometry.isValid) geometry else geometry.buffer(0.0) }
                .getOrElse { geometry.buffer(0.0) }
        } else geometry
    }

    private fun safeIntersection(left: Geometry, right: Geometry, outputDimension: Int): Geometry? {
        val leftDimension = leafGeometries(left).maxOfOrNull { it.dimension } ?: outputDimension
        val rightDimension = leafGeometries(right).maxOfOrNull { it.dimension } ?: outputDimension
        val a = geometryForDimension(left, leftDimension)?.let { repairedForOverlay(it) } ?: return null
        val b = geometryForDimension(right, rightDimension)?.let { repairedForOverlay(it) } ?: return null
        val result = try {
            a.intersection(b)
        } catch (first: Exception) {
            if (a.dimension == 2 || b.dimension == 2) {
                repairedForOverlay(a).buffer(0.0).intersection(repairedForOverlay(b).buffer(0.0))
            } else throw first
        }
        if (result.isEmpty) return null
        return geometryForDimension(result, outputDimension)
    }

    private fun safeDifference(input: Geometry, mask: Geometry, outputDimension: Int): Geometry? {
        val inputDimension = leafGeometries(input).maxOfOrNull { it.dimension } ?: outputDimension
        val maskDimension = leafGeometries(mask).maxOfOrNull { it.dimension } ?: outputDimension
        val a = geometryForDimension(input, inputDimension)?.let { repairedForOverlay(it) } ?: return null
        val b = geometryForDimension(mask, maskDimension)?.let { repairedForOverlay(it) } ?: return null
        val result = try {
            a.difference(b)
        } catch (first: Exception) {
            if (a.dimension == 2 || b.dimension == 2) {
                repairedForOverlay(a).buffer(0.0).difference(repairedForOverlay(b).buffer(0.0))
            } else throw first
        }
        if (result.isEmpty) return null
        return geometryForDimension(result, outputDimension)
    }

    private fun outputType(dimension: Int): String = when (dimension) {
        2 -> "MultiPolygon"
        1 -> "MultiLineString"
        else -> "MultiPoint"
    }

'''
if "private fun layerDimension(layer: GisLayer)" not in src:
    marker = "    fun buffer(l:GisLayer,distanceMeters:Double):GisLayer {"
    if src.count(marker) != 1:
        raise SystemExit("Could not locate VectorAnalysis insertion point")
    src = src.replace(marker, helpers + marker, 1)

clip = r'''    fun clip(input:GisLayer,mask:GisLayer):GisLayer {
        require(mask.features.isNotEmpty()) { "Clip mask has no features" }
        val dimension = layerDimension(input)
        val maskDimension = layerDimension(mask)
        val maskGeometries = mask.features.mapNotNull { geometryForDimension(it.geometry, maskDimension)?.let { geometry -> repairedForOverlay(geometry) } }
        require(maskGeometries.isNotEmpty()) { "Clip mask contains no usable geometries" }
        val union = UnaryUnionOp.union(maskGeometries)
        val out = input.features.mapNotNull { feature ->
            val geometry = safeIntersection(feature.geometry, union, dimension) ?: return@mapNotNull null
            GisFeature(geometry=geometry,attributes=LinkedHashMap(feature.attributes))
        }.toMutableList()
        return GisLayer(name=input.name + "_Clip",geometryType=outputType(dimension),crs=input.crs,features=out)
    }'''
src = replace_method(src, "    fun clip(input:GisLayer,mask:GisLayer):GisLayer {", clip, "Clip")

intersect = r'''    fun intersect(a:GisLayer,b:GisLayer):GisLayer {
        require(a.crs==b.crs) { "Input layers must use the same CRS" }
        require(a.features.isNotEmpty() && b.features.isNotEmpty()) { "Both layers must contain features" }
        val dimension = minOf(layerDimension(a), layerDimension(b))
        val out = mutableListOf<GisFeature>()
        for (left in a.features) for (right in b.features) {
            val geometry = safeIntersection(left.geometry, right.geometry, dimension) ?: continue
            val attrs = LinkedHashMap<String,String>()
            left.attributes.forEach { (key,value) ->
                attrs[if (key in right.attributes) "input_" + key else key] = value
            }
            right.attributes.forEach { (key,value) ->
                attrs[if (key in left.attributes) "overlay_" + key else key] = value
            }
            out.add(GisFeature(geometry=geometry,attributes=attrs))
        }
        return GisLayer(
            name=a.name + "_Intersect",
            geometryType=outputType(dimension),
            crs=a.crs,
            features=out
        )
    }'''
src = replace_method(src, "    fun intersect(a:GisLayer,b:GisLayer):GisLayer {", intersect, "Intersect")

erase = r'''    fun erase(input:GisLayer,eraseLayer:GisLayer):GisLayer {
        require(input.crs==eraseLayer.crs) { "Input layers must use the same CRS" }
        require(eraseLayer.features.isNotEmpty()) { "Erase layer has no features" }
        val dimension = layerDimension(input)
        val maskDimension = layerDimension(eraseLayer)
        val maskParts = eraseLayer.features.mapNotNull { geometryForDimension(it.geometry, maskDimension) }
        require(maskParts.isNotEmpty()) { "Erase layer contains no usable geometries" }
        val mask = repairedForOverlay(UnaryUnionOp.union(maskParts))
        val out = input.features.mapNotNull { feature ->
            val normalizedInput = geometryForDimension(feature.geometry, dimension)
                ?: return@mapNotNull null
            val geometry = safeDifference(normalizedInput, mask, dimension) ?: return@mapNotNull null
            GisFeature(geometry=geometry,attributes=LinkedHashMap(feature.attributes))
        }.toMutableList()
        return GisLayer(
            name=input.name + "_Erase",
            geometryType=outputType(dimension),
            crs=input.crs,
            features=out
        )
    }'''
src = replace_method(src, "    fun erase(input:GisLayer,eraseLayer:GisLayer):GisLayer {", erase, "Erase")

# Union and Identity also normalize their outputs so they cannot reintroduce a
# mixed GeometryCollection that breaks the next processing/export operation.
union = r'''    fun union(a:GisLayer,b:GisLayer):GisLayer {
        require(a.crs==b.crs) { "Input layers must use the same CRS" }
        require(a.features.isNotEmpty() && b.features.isNotEmpty())
        val dimension = minOf(layerDimension(a), layerDimension(b))
        val out = mutableListOf<GisFeature>()
        val dimensionA = layerDimension(a)
        val dimensionB = layerDimension(b)
        val maskA = UnaryUnionOp.union(a.features.mapNotNull { geometryForDimension(it.geometry, dimensionA)?.let { geometry -> repairedForOverlay(geometry) } })
        val maskB = UnaryUnionOp.union(b.features.mapNotNull { geometryForDimension(it.geometry, dimensionB)?.let { geometry -> repairedForOverlay(geometry) } })
        for (left in a.features) for (right in b.features) {
            val overlap = safeIntersection(left.geometry, right.geometry, dimension) ?: continue
            val attrs = LinkedHashMap<String,String>()
            left.attributes.forEach { (key,value) -> attrs[if (key in right.attributes) "input_" + key else key] = value }
            right.attributes.forEach { (key,value) -> attrs[if (key in left.attributes) "overlay_" + key else key] = value }
            out.add(GisFeature(geometry=overlap,attributes=attrs))
        }
        for (feature in a.features) {
            val remainder = safeDifference(feature.geometry, maskB, dimension) ?: continue
            out.add(GisFeature(geometry=remainder,attributes=LinkedHashMap(feature.attributes)))
        }
        for (feature in b.features) {
            val remainder = safeDifference(feature.geometry, maskA, dimension) ?: continue
            out.add(GisFeature(geometry=remainder,attributes=LinkedHashMap(feature.attributes)))
        }
        return GisLayer(name=a.name + "_" + b.name + "_Union",geometryType=outputType(dimension),crs=a.crs,features=out)
    }'''
src = replace_method(src, "    fun union(a:GisLayer,b:GisLayer):GisLayer {", union, "Union")

identity = r'''    fun identity(input:GisLayer,overlay:GisLayer):GisLayer {
        require(input.crs==overlay.crs) { "Input layers must use the same CRS" }
        val dimension = minOf(layerDimension(input), layerDimension(overlay))
        val overlayDimension = layerDimension(overlay)
        val overlayUnion = UnaryUnionOp.union(overlay.features.mapNotNull { geometryForDimension(it.geometry, overlayDimension)?.let { geometry -> repairedForOverlay(geometry) } })
        val out = mutableListOf<GisFeature>()
        for (left in input.features) {
            for (right in overlay.features) {
                val overlap = safeIntersection(left.geometry,right.geometry,dimension) ?: continue
                val attrs = LinkedHashMap(left.attributes)
                right.attributes.forEach { (key,value) -> attrs[if (key in attrs) "overlay_" + key else key] = value }
                out.add(GisFeature(geometry=overlap,attributes=attrs))
            }
            val rest = safeDifference(left.geometry,overlayUnion,dimension)
            if (rest != null) out.add(GisFeature(geometry=rest,attributes=LinkedHashMap(left.attributes)))
        }
        return GisLayer(name=input.name + "_Identity",geometryType=outputType(dimension),crs=input.crs,features=out)
    }'''
src = replace_method(src, "    fun identity(input:GisLayer,overlay:GisLayer):GisLayer {", identity, "Identity")

for check in (
    "private fun layerDimension(layer: GisLayer)",
    "private fun safeIntersection(",
    "private fun safeDifference(",
    'geometryType=outputType(dimension)',
):
    if check not in src:
        raise SystemExit("Vector overlay post-check failed: " + check)

PATH.write_text(src, encoding="utf-8")
print("Normalized Intersect, Erase, Clip, Union and Identity geometry results by geometry dimension.")
