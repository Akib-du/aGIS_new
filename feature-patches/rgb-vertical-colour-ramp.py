from pathlib import Path

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = path.read_text(encoding="utf-8")

old = '''              0 -> {
                  heading("Multiband RGB")
                  val channels = listOf(
                      Triple("R • Band " + raster.redBand, Color.BLACK, Color.RED),
                      Triple("G • Band " + raster.greenBand, Color.BLACK, Color.GREEN),
                      Triple("B • Band " + raster.blueBand, Color.BLACK, Color.BLUE)
                  )
                  channels.forEach { channel ->
                      val row = LinearLayout(this).apply {
                          orientation = LinearLayout.HORIZONTAL
                          gravity = Gravity.CENTER_VERTICAL
                      }
                      row.addView(TextView(this).apply {
                          text = channel.first
                          textSize = 8.5f
                          setTextColor(uiText)
                      }, LinearLayout.LayoutParams(dp(72), dp(17)))
                      row.addView(View(this).apply {
                          background = android.graphics.drawable.GradientDrawable(
                              android.graphics.drawable.GradientDrawable.Orientation.LEFT_RIGHT,
                              intArrayOf(channel.second, channel.third)
                          ).apply { cornerRadius = dp(2).toFloat() }
                      }, LinearLayout.LayoutParams(0, dp(11), 1f))
                      panel.addView(row)
                  }
              }'''

new = '''              0 -> {
                  heading("RGB • Continuous colour ramp")
                  val ramp = listOf(
                      Color.WHITE,
                      Color.YELLOW,
                      Color.RED,
                      Color.MAGENTA,
                      Color.BLUE,
                      Color.CYAN,
                      Color.GREEN,
                      Color.BLACK
                  )
                  val row = LinearLayout(this).apply {
                      orientation = LinearLayout.HORIZONTAL
                      gravity = Gravity.CENTER_VERTICAL
                      setPadding(0, dp(2), 0, dp(2))
                  }
                  val labels = LinearLayout(this).apply {
                      orientation = LinearLayout.VERTICAL
                      gravity = Gravity.CENTER_VERTICAL
                  }
                  labels.addView(TextView(this).apply {
                      text = "255"
                      textSize = 8.5f
                      setTextColor(uiMuted)
                  })
                  labels.addView(View(this), LinearLayout.LayoutParams(1, 0, 1f))
                  labels.addView(TextView(this).apply {
                      text = "0"
                      textSize = 8.5f
                      setTextColor(uiMuted)
                  })
                  row.addView(labels, LinearLayout.LayoutParams(dp(30), dp(104)))
                  row.addView(View(this).apply {
                      background = android.graphics.drawable.GradientDrawable(
                          android.graphics.drawable.GradientDrawable.Orientation.TOP_BOTTOM,
                          ramp.toIntArray()
                      ).apply {
                          cornerRadius = dp(2).toFloat()
                          setStroke(dp(1), 0xff9aa5ad.toInt())
                      }
                  }, LinearLayout.LayoutParams(dp(18), dp(104)))
                  panel.addView(row)
              }'''

count = source.count(old)
if count != 1:
    raise SystemExit(f"RGB legend block expected exactly once, found {count}")
source = source.replace(old, new, 1)
path.write_text(source, encoding="utf-8")
print("Replaced RGB channel labels with a vertical continuous colour ramp.")
