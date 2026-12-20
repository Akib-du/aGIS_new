import re
import textwrap
from pathlib import Path

path = Path("agis14/app/src/main/java/com/agis/app/MainActivity.kt")
source = path.read_text(encoding="utf-8")

if "RGB • Continuous colour ramp" in source and "GradientDrawable.Orientation.TOP_BOTTOM" in source:
    print("RGB vertical continuous colour ramp is already applied.")
else:
    when_marker = "when (raster.renderer) {"
    when_start = source.find(when_marker)
    if when_start < 0:
        raise SystemExit("Raster renderer legend switch was not found.")

    # Match the complete RGB (0) branch independent of the source indentation.
    pattern = re.compile(
        r"(?m)^(?P<indent>[ \\t]*)0 -> \\{\\n.*?(?=^(?P=indent)1 -> \\{)"
    )
    match = pattern.search(source, when_start)
    if not match:
        nearby = source[when_start:when_start + 1800]
        raise SystemExit("RGB renderer branch boundaries were not found. Source excerpt:\\n" + nearby)

    branch = """
0 -> {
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
}"""
    indent = match.group("indent")
    replacement = textwrap.indent(textwrap.dedent(branch).strip("\\n"), indent)
    source = source[:match.start()] + replacement + source[match.end():]
    path.write_text(source, encoding="utf-8")
    print("Replaced RGB channel labels with a vertical continuous colour ramp.")
