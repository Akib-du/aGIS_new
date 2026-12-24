#!/usr/bin/env python3
"""Install the offline aGIS documentation books and replace the old Help dialog."""

from pathlib import Path
import shutil

ROOT = Path("agis14/app/src/main")
MAIN = ROOT / "java/com/agis/app/MainActivity.kt"
MANIFEST = ROOT / "AndroidManifest.xml"
ASSETS = ROOT / "assets/documentation"
DOC_SOURCE = Path("feature-patches/documentation")
APP_JAVA = ROOT / "java/com/agis/app"
MAIN_ACTIVITY = APP_JAVA / "DocumentationActivity.kt"

REQUIRED_DOCS = [
    "index.html",
    "quick-start.html",
    "user-guide.html",
    "styles.css",
    "book.js",
]
for name in REQUIRED_DOCS:
    src = DOC_SOURCE / name
    if not src.is_file() or src.stat().st_size < 100:
        raise SystemExit(f"Documentation asset missing or unexpectedly small: {src}")

main = MAIN.read_text(encoding="utf-8")
manifest = MANIFEST.read_text(encoding="utf-8")

old_menu_line = next(
    (line for line in main.splitlines() if 'Triple("▤", "Getting Started")' in line),
    None,
)
new_menu_line = '                Triple("▤", "Documentation") { startActivity(Intent(this, DocumentationActivity::class.java)) },'
if old_menu_line:
    main = main.replace(old_menu_line, new_menu_line, 1)
elif 'Triple("▤", "Documentation") { startActivity(Intent(this, DocumentationActivity::class.java)) },' not in main:
    raise SystemExit("Could not locate the existing Getting Started Help action")

if 'android:name=".DocumentationActivity"' not in manifest:
    anchor = '<activity android:name=".LayoutActivity" android:exported="false"/>'
    if manifest.count(anchor) != 1:
        raise SystemExit("Could not find the LayoutActivity manifest insertion point")
    manifest = manifest.replace(
        anchor,
        anchor + '\n<activity android:name=".DocumentationActivity" android:exported="false"/>',
        1,
    )

activity = r'''package com.agis.app

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.ViewGroup
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout

/**
 * Offline in-app documentation viewer. All documentation is packaged under
 * android_asset/documentation; this Activity does not require network access.
 */
class DocumentationActivity : Activity() {
    private var documentationWebView: WebView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        window.statusBarColor = Color.rgb(12, 23, 37)
        window.navigationBarColor = Color.rgb(12, 23, 37)

        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.rgb(12, 23, 37))
        }
        val webView = WebView(this).apply {
            layoutParams = FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
            setBackgroundColor(Color.rgb(12, 23, 37))
            isVerticalScrollBarEnabled = true
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            settings.allowContentAccess = false
            settings.javaScriptCanOpenWindowsAutomatically = false
            settings.builtInZoomControls = true
            settings.displayZoomControls = false
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(
                    view: WebView?,
                    request: WebResourceRequest?
                ): Boolean {
                    val scheme = request?.url?.scheme ?: return true
                    // Only local packaged documentation pages and in-page links are allowed.
                    return scheme != "file" && scheme != "about"
                }
            }
        }
        root.addView(webView)
        setContentView(root)
        documentationWebView = webView
        webView.loadUrl("file:///android_asset/documentation/index.html")
    }

    @Deprecated("Deprecated in Android API 33; retained for backwards compatibility")
    override fun onBackPressed() {
        val webView = documentationWebView
        if (webView?.canGoBack() == true) {
            webView.goBack()
        } else {
            super.onBackPressed()
        }
    }

    override fun onDestroy() {
        documentationWebView?.apply {
            stopLoading()
            webChromeClient = null
            webViewClient = WebViewClient()
            removeAllViews()
            destroy()
        }
        documentationWebView = null
        super.onDestroy()
    }
}
'''
if MAIN_ACTIVITY.exists():
    existing = MAIN_ACTIVITY.read_text(encoding="utf-8")
    if existing != activity:
        raise SystemExit("DocumentationActivity.kt exists with unexpected content; refusing to overwrite")
else:
    MAIN_ACTIVITY.write_text(activity, encoding="utf-8")

if 'Triple("▤", "Getting Started")' in main:
    raise SystemExit("The old Getting Started dialog entry remains in Help")
if 'Triple("▤", "Documentation") { startActivity(Intent(this, DocumentationActivity::class.java)) },' not in main:
    raise SystemExit("Documentation Help command was not installed")
if 'android:name=".DocumentationActivity"' not in manifest:
    raise SystemExit("DocumentationActivity is missing from AndroidManifest.xml")

MAIN.write_text(main, encoding="utf-8")
MANIFEST.write_text(manifest, encoding="utf-8")

ASSETS.mkdir(parents=True, exist_ok=True)
for name in REQUIRED_DOCS:
    shutil.copy2(DOC_SOURCE / name, ASSETS / name)

# Basic offline-link checks catch accidental references to missing pages.
index = (ASSETS / "index.html").read_text(encoding="utf-8")
quick = (ASSETS / "quick-start.html").read_text(encoding="utf-8")
guide = (ASSETS / "user-guide.html").read_text(encoding="utf-8")
for page in ("quick-start.html", "user-guide.html"):
    if f'href="{page}"' not in index:
        raise SystemExit(f"Documentation home is missing its {page} link")
if 'href="user-guide.html#geoprocessing"' not in quick:
    raise SystemExit("Quick Start is missing its advanced geoprocessing cross-link")
if "Topographic Wetness Index" not in guide or "Getis-Ord Gi*" not in guide or "Buffer" not in guide or "Intersect" not in guide:
    raise SystemExit("Advanced GIS documentation is missing expected tool coverage")

print("Installed offline documentation books:")
for name in REQUIRED_DOCS:
    print(f"  {ASSETS / name} ({(ASSETS / name).stat().st_size:,} bytes)")
print("Replaced the Help > Getting Started dialog with Help > Documentation.")
print("Documentation Activity, manifest registration, local navigation and offline asset checks passed.")
