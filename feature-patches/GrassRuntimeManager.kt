package com.agis.app

import android.content.Context
import java.io.File
import java.io.FileOutputStream
import java.util.zip.ZipInputStream

/** Installs the slim, app-private GRASS GIS 8.6 runtime asset on first use. */
object GrassRuntimeManager {
    private const val ASSET_NAME = "grass-runtime.zip"
    private const val RUNTIME_VERSION = "8.6.0"

    @Synchronized
    fun ensureInstalled(context: Context): String {
        val app = context.applicationContext
        val destination = File(app.filesDir, "grass-runtime")
        val gisbase = File(destination, "opt/grass/lib/grass86")
        val marker = File(destination, ".agis-grass-ready-8.6.0")
        val required = listOf(
            File(gisbase, "bin/g.version"), File(gisbase, "bin/r.watershed"),
            File(gisbase, "bin/r.slope.aspect"), File(gisbase, "bin/r.out.gdal"),
            File(gisbase, "etc/python/grass/script/__init__.py")
        )
        if (marker.isFile && required.all { it.isFile }) return destination.absolutePath

        val staging = File(app.filesDir, "grass-runtime.installing")
        staging.deleteRecursively()
        check(staging.mkdirs()) { "Could not create GRASS runtime staging directory" }
        try {
            app.assets.open(ASSET_NAME).use { raw ->
                ZipInputStream(raw.buffered()).use { zip ->
                    val buffer = ByteArray(1024 * 1024)
                    while (true) {
                        val entry = zip.nextEntry ?: break
                        val relative = entry.name.replace('\\', '/')
                        require(!relative.startsWith("/") && relative.split('/').none { it == ".." }) {
                            "Unsafe path inside GRASS runtime asset"
                        }
                        val output = File(staging, relative).canonicalFile
                        val base = staging.canonicalFile
                        require(output == base || output.path.startsWith(base.path + File.separator)) {
                            "GRASS runtime asset path escaped its destination"
                        }
                        if (entry.isDirectory) {
                            check(output.exists() || output.mkdirs()) { "Could not create GRASS directory" }
                        } else {
                            output.parentFile?.let { parent ->
                                check(parent.exists() || parent.mkdirs()) { "Could not create GRASS parent directory" }
                            }
                            FileOutputStream(output).use { target ->
                                while (true) {
                                    val count = zip.read(buffer)
                                    if (count <= 0) break
                                    target.write(buffer, 0, count)
                                }
                            }
                        }
                        zip.closeEntry()
                    }
                }
            }

            val stagedGisbase = File(staging, "opt/grass/lib/grass86")
            val stagedRequired = listOf(
                File(stagedGisbase, "bin/g.version"), File(stagedGisbase, "bin/r.watershed"),
                File(stagedGisbase, "bin/r.slope.aspect"), File(stagedGisbase, "bin/r.out.gdal"),
                File(stagedGisbase, "etc/python/grass/script/__init__.py")
            )
            check(stagedRequired.all { it.isFile }) { "GRASS runtime asset is incomplete or corrupt" }

            // AssetManager extraction does not preserve POSIX execute permissions.
            listOf(File(stagedGisbase, "bin"), File(stagedGisbase, "scripts"),
                File(staging, "opt/grass/bin")).forEach { directory ->
                directory.walkTopDown().filter { it.isFile }.forEach { file ->
                    check(file.setExecutable(true, false) || file.canExecute()) {
                        "Could not mark GRASS executable: " + file.name
                    }
                }
            }
            File(staging, marker.name).writeText("GRASS GIS " + RUNTIME_VERSION)
            destination.deleteRecursively()
            check(staging.renameTo(destination)) { "Could not activate installed GRASS runtime" }
        } catch (error: Exception) {
            staging.deleteRecursively()
            throw IllegalStateException(
                "Could not install GRASS GIS " + RUNTIME_VERSION + ". Check free storage and APK asset. " +
                    (error.message ?: error.javaClass.simpleName), error
            )
        }
        check(required.all { it.isFile }) { "Installed GRASS runtime failed its post-install check" }
        return destination.absolutePath
    }
}
