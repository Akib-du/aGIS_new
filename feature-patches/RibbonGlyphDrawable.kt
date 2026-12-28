package com.agis.app

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RectF
import android.graphics.drawable.Drawable
import android.graphics.PixelFormat

/** Original, lightweight GIS ribbon glyphs drawn in code (no proprietary ArcGIS artwork). */
class RibbonGlyphDrawable(private val tool: String, private val accent: Int = Color.rgb(74, 157, 230)) : Drawable() {
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.STROKE; strokeWidth = 2.8f; strokeCap = Paint.Cap.ROUND; strokeJoin = Paint.Join.ROUND; color = accent }
    private val fill = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL; color = accent }
    private val path = Path()
    private fun line(c: Canvas, vararg xy: Float) { if (xy.size < 4) return; path.reset(); path.moveTo(xy[0], xy[1]); var i=2; while(i+1<xy.size){path.lineTo(xy[i],xy[i+1]);i+=2}; c.drawPath(path,paint) }
    private fun circle(c: Canvas,x:Float,y:Float,r:Float,filled:Boolean=false){c.drawCircle(x,y,r,if(filled)fill else paint)}
    override fun draw(canvas: Canvas) {
        val b=bounds; canvas.save(); canvas.translate(b.left.toFloat(),b.top.toFloat()); canvas.scale(b.width()/48f,b.height()/48f); val c=canvas
        when(tool) {
            "Point" -> circle(c,24f,24f,7f,true)
            "MultiPoint" -> { circle(c,14f,15f,4f,true);circle(c,32f,13f,4f,true);circle(c,25f,32f,4f,true);circle(c,12f,34f,3f,true) }
            "Line","LineString" -> { line(c,7f,34f,17f,15f,28f,29f,41f,9f);circle(c,7f,34f,3f,true);circle(c,41f,9f,3f,true) }
            "Polygon" -> { line(c,8f,16f,24f,6f,41f,17f,35f,39f,12f,39f,8f,16f);circle(c,24f,6f,2.5f,true) }
            "Finish Sketch" -> { line(c,8f,25f,19f,36f,40f,12f);circle(c,24f,24f,19f) }
            "Undo Vertex" -> { line(c,11f,18f,20f,9f,20f,15f,32f,15f,39f,22f,39f,31f,31f,37f,20f,37f);line(c,11f,18f,21f,27f) }
            "Cancel Sketch","Delete Feature" -> { line(c,12f,12f,36f,36f);line(c,36f,12f,12f,36f) }
            "Create Layer" -> { c.drawRoundRect(RectF(8f,8f,35f,35f),3f,3f,paint);line(c,20f,17f,20f,30f);line(c,13.5f,23.5f,26.5f,23.5f);line(c,14f,40f,40f,40f) }
            "Select Features" -> line(c,10f,6f,11f,39f,19f,30f,25f,42f,30f,39f,24f,27f,38f,27f,10f,6f)
            "Move" -> { line(c,24f,5f,24f,43f);line(c,5f,24f,43f,24f);line(c,18f,12f,24f,5f,30f,12f);line(c,18f,36f,24f,43f,30f,36f);line(c,12f,18f,5f,24f,12f,30f);line(c,36f,18f,43f,24f,36f,30f) }
            "Rotate" -> { c.drawArc(RectF(8f,8f,40f,40f),35f,285f,false,paint);line(c,35f,8f,40f,8f,40f,14f) }
            "Scale" -> { line(c,8f,18f,8f,8f,18f,8f);line(c,30f,8f,40f,8f,40f,18f);line(c,8f,30f,8f,40f,18f,40f);line(c,30f,40f,40f,40f,40f,30f);line(c,15f,33f,33f,15f) }
            "Add Vertex" -> { line(c,8f,32f,24f,12f,40f,32f);circle(c,24f,12f,3f,true);line(c,24f,24f,24f,43f);line(c,15f,34f,33f,34f) }
            "Delete Vertex" -> { line(c,8f,32f,24f,12f,40f,32f);circle(c,24f,12f,3f,true);line(c,17f,39f,31f,39f) }
            "Merge" -> { c.drawOval(RectF(5f,11f,27f,34f),paint);c.drawOval(RectF(21f,14f,43f,37f),paint);line(c,16f,24f,32f,24f) }
            "Vertex Edit" -> { line(c,8f,34f,23f,12f,40f,34f);circle(c,8f,34f,4f,true);circle(c,23f,12f,4f,true);circle(c,40f,34f,4f,true) }
            "Attribute Table" -> { c.drawRoundRect(RectF(6f,8f,42f,40f),3f,3f,paint);line(c,6f,19f,42f,19f);line(c,6f,29f,42f,29f);line(c,18f,8f,18f,40f);line(c,30f,8f,30f,40f) }
            "Edit Attributes" -> { line(c,10f,35f,13f,25f,31f,7f,40f,16f,22f,34f,10f,35f);line(c,27f,11f,36f,20f) }
            "Export Layer","Export Features" -> { line(c,24f,6f,24f,30f);line(c,15f,21f,24f,30f,33f,21f);line(c,8f,34f,8f,41f,40f,41f,40f,34f) }
            else -> { circle(c,24f,24f,16f);line(c,24f,13f,24f,35f);line(c,13f,24f,35f,24f) }
        }
        canvas.restore()
    }
    override fun setAlpha(alpha:Int){paint.alpha=alpha;fill.alpha=alpha;invalidateSelf()}
    override fun setColorFilter(colorFilter:android.graphics.ColorFilter?){paint.colorFilter=colorFilter;fill.colorFilter=colorFilter;invalidateSelf()}
    @Deprecated("Deprecated in Java") override fun getOpacity():Int=PixelFormat.TRANSLUCENT
}
