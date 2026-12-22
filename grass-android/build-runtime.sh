#!/usr/bin/env bash
set -Eeuo pipefail

GRASS_VERSION="${GRASS_VERSION:-8.6.0}"
ANDROID_API="${ANDROID_API:-24}"
ABI="${ANDROID_ABI:-arm64-v8a}"
JOBS="${BUILD_JOBS:-3}"
: "${ANDROID_NDK_HOME:?ANDROID_NDK_HOME is required}"
: "${GDAL_PREFIX:?GDAL_PREFIX is required}"
: "${RUNNER_TEMP:?RUNNER_TEMP is required}"

case "$ABI" in
  arm64-v8a) NDK_TRIPLE=aarch64-linux-android ;;
  *) echo "Unsupported ABI: $ABI" >&2; exit 2 ;;
esac

NDK_HOST=linux-x86_64
NDK_BIN="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/$NDK_HOST/bin"
NDK_SYSROOT="$ANDROID_NDK_HOME/toolchains/llvm/prebuilt/$NDK_HOST/sysroot"
CC="$NDK_BIN/${NDK_TRIPLE}${ANDROID_API}-clang"
CXX="$NDK_BIN/${NDK_TRIPLE}${ANDROID_API}-clang++"

test -x "$CC"
test -x "$CXX"
test -f "$GDAL_PREFIX/include/gdal.h"
test -f "$GDAL_PREFIX/include/proj.h"
test -f "$GDAL_PREFIX/lib/libgdal.so"
test -d "$GDAL_PREFIX/share/gdal"
test -d "$GDAL_PREFIX/share/proj"

echo "== Android toolchain =="
"$CC" --version | head -n 1
echo "NDK: $ANDROID_NDK_HOME"
echo "API: $ANDROID_API | ABI: $ABI"
echo "GDAL prefix: $GDAL_PREFIX"

# GRASS requires SQLite for its default database driver. Build a target
# SQLite library if the existing Android GDAL prefix does not provide one.
SQLITE_LIB="$GDAL_PREFIX/lib/libsqlite3.so"
if [[ ! -f "$GDAL_PREFIX/include/sqlite3.h" || ! -e "$SQLITE_LIB" ]]; then
  echo "SQLite missing from GDAL prefix; building SQLite 3.50.4 for Android."
  SQLITE_SRC="$RUNNER_TEMP/sqlite-src"
  mkdir -p "$SQLITE_SRC"
  curl --fail --location --retry 5 --retry-all-errors \
    "https://sqlite.org/2025/sqlite-autoconf-3500400.tar.gz" \
    -o "$RUNNER_TEMP/sqlite-autoconf-3500400.tar.gz"
  tar -xzf "$RUNNER_TEMP/sqlite-autoconf-3500400.tar.gz" -C "$SQLITE_SRC"
  SQLITE_DIR="$(find "$SQLITE_SRC" -mindepth 1 -maxdepth 1 -type d -name 'sqlite-autoconf-*' | head -n 1)"
  test -n "$SQLITE_DIR"
  (
    cd "$SQLITE_DIR"
    CC="$CC" CFLAGS="-O2 -fPIC" ./configure \
      --host=aarch64-linux-android \
      --prefix="$GDAL_PREFIX" \
      --disable-static --enable-shared --disable-readline --disable-tcl
    make -j"$JOBS"
    make install
  )
fi
test -f "$GDAL_PREFIX/include/sqlite3.h"
test -e "$GDAL_PREFIX/lib/libsqlite3.so"

find_config_dir() {
  local filename="$1"
  find "$GDAL_PREFIX" -type f -name "$filename" -print -quit | xargs -r dirname
}

GDAL_DIR="$(find_config_dir GDALConfig.cmake)"
PROJ_DIR="$(find "$GDAL_PREFIX" -type f \( -name PROJConfig.cmake -o -name proj-config.cmake \) -print -quit | xargs -r dirname)"
if [[ -z "$GDAL_DIR" ]]; then
  echo "GDALConfig.cmake missing from Android prefix." >&2
  find "$GDAL_PREFIX" -maxdepth 5 -type f -iname '*gdal*config*.cmake' -print | head -80
  exit 1
fi
if [[ -z "$PROJ_DIR" ]]; then
  echo "PROJ CMake config not found; using the verified Android headers and shared library."
fi

export PATH="$GDAL_PREFIX/bin:$PATH"
export PKG_CONFIG_PATH="$GDAL_PREFIX/lib/pkgconfig:$GDAL_PREFIX/share/pkgconfig"
export PKG_CONFIG_LIBDIR="$PKG_CONFIG_PATH"

SRC_DIR="$RUNNER_TEMP/grass-src"
BUILD_DIR="$RUNNER_TEMP/grass-build"
INSTALL_ROOT="$RUNNER_TEMP/grass-install"
BUNDLE="$RUNNER_TEMP/grass-android-arm64"
rm -rf "$SRC_DIR" "$BUILD_DIR" "$INSTALL_ROOT" "$BUNDLE"

echo "== Fetching official GRASS source $GRASS_VERSION =="
git clone --depth 1 --branch "$GRASS_VERSION" https://github.com/OSGeo/grass.git "$SRC_DIR"
test -f "$SRC_DIR/CMakeLists.txt"

# Android API 24's Bionic headers expose langinfo.h without nl_langinfo().
# GRASS already falls back to UTF-8 when no encoding is returned, so avoid
# the unavailable Android symbol in every affected GIS C source file.
python3 - "$SRC_DIR/lib/gis" <<'PY'
import pathlib, sys
root = pathlib.Path(sys.argv[1])
patched = []
for path in root.rglob("*.c"):
    source = path.read_text()
    if "nl_langinfo(" not in source:
        continue
    guard = "#if defined(HAVE_LANGINFO_H)"
    if guard not in source:
        raise SystemExit(f"nl_langinfo() found without expected guard in {path}")
    path.write_text(source.replace(
        guard,
        "#if defined(HAVE_LANGINFO_H) && !defined(__ANDROID__)"
    ))
    patched.append(str(path.relative_to(root)))
if not patched:
    raise SystemExit("No nl_langinfo() C sources were patched")
print("Applied Android UTF-8 fallback in: " + ", ".join(patched))
PY

# GRASS 8.6.0 unconditionally wires fontcap generation to g.mkfontcap even
# when Freetype is disabled. This headless Android build intentionally omits
# desktop font rendering, so guard that optional target and its generated file.
python3 - "$SRC_DIR/general/CMakeLists.txt" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
source = path.read_text()
old = """add_dependencies(g.mkfontcap fonts)

# TODO(FHS): rewire ${OUTDIR} path to ${PREFIX} in installed version of fontcap
set(fontcap_file ${OUTDIR}/${GRASS_INSTALL_ETCDIR}/fontcap)

add_custom_command(
    OUTPUT ${fontcap_file}
    COMMAND ${CMAKE_COMMAND} -E make_directory ${OUTDIR}/${GRASS_INSTALL_ETCDIR}
    COMMAND ${grass_env_command} $<TARGET_FILE:g.mkfontcap> -s > ${fontcap_file}
    DEPENDS g.mkfontcap fonts
    VERBATIM
)

add_custom_target(generate_fontcap ALL DEPENDS ${fontcap_file})

install(FILES ${fontcap_file} DESTINATION ${GRASS_INSTALL_ETCDIR})
"""
new = """if(TARGET g.mkfontcap)
    add_dependencies(g.mkfontcap fonts)

    # TODO(FHS): rewire ${OUTDIR} path to ${PREFIX} in installed version of fontcap
    set(fontcap_file ${OUTDIR}/${GRASS_INSTALL_ETCDIR}/fontcap)

    add_custom_command(
        OUTPUT ${fontcap_file}
        COMMAND ${CMAKE_COMMAND} -E make_directory ${OUTDIR}/${GRASS_INSTALL_ETCDIR}
        COMMAND ${grass_env_command} $<TARGET_FILE:g.mkfontcap> -s > ${fontcap_file}
        DEPENDS g.mkfontcap fonts
        VERBATIM
    )

    add_custom_target(generate_fontcap ALL DEPENDS ${fontcap_file})
    install(FILES ${fontcap_file} DESTINATION ${GRASS_INSTALL_ETCDIR})
else()
    # The top-level build expects this target even when fonts are disabled.
    add_custom_target(generate_fontcap)
endif()
"""
if old not in source:
    raise SystemExit("Expected GRASS fontcap CMake block not found; refusing unsafe patch")
path.write_text(source.replace(old, new, 1))
print("Applied headless Android fontcap target guard.")
PY

# Android Bionic does not implement pthread_cancel(). Stop GRASS worker
# threads cooperatively: wake their condition variable and let the worker
# observe its cancel flag before joining it.
python3 - "$SRC_DIR/lib/gis/worker.c" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
source = path.read_text()
old_wait = """        while (!w->func)
            pthread_cond_wait(&w->cond, &w->mutex);

        (*w->func)(w->closure);
"""
new_wait = """        while (!w->func && !w->cancel)
            pthread_cond_wait(&w->cond, &w->mutex);

        if (w->cancel) {
            pthread_mutex_unlock(&w->mutex);
            break;
        }

        (*w->func)(w->closure);
"""
old_cancel = """        w->cancel = 1;
        pthread_cancel(w->thread);
"""
new_cancel = """        pthread_mutex_lock(&w->mutex);
        w->cancel = 1;
        pthread_cond_signal(&w->cond);
        pthread_mutex_unlock(&w->mutex);
"""
if source.count(old_wait) != 1 or source.count(old_cancel) != 1:
    raise SystemExit("Unexpected GRASS worker.c structure; refusing unsafe patch")
source = source.replace(old_wait, new_wait, 1).replace(old_cancel, new_cancel, 1)
path.write_text(source)
print("Patched GRASS worker shutdown to use Android-compatible condition signalling.")
PY

# Color-table thumbnails are only used by the desktop GUI and require the
# Cairo rendering driver. They are not part of this headless Android runtime.
python3 - "$SRC_DIR/CMakeLists.txt" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
source = path.read_text()
start = "add_custom_target(\n    r_colors_thumbnails"
end = "\nset(misc_files\n    AUTHORS"
if source.count(start) != 1 or source.count(end) != 1:
    raise SystemExit("Expected one GRASS color-thumbnail target block")
source = source.replace(start, "if(WITH_CAIRO AND WITH_GUI)\n" + start, 1)
source = source.replace(end, "\nendif()\n" + end, 1)
path.write_text(source)
print("Disabled desktop-only Cairo thumbnails for the headless Android build.")
PY

# Static helper data for Python command scripts must be installed from the
# source tree. The upstream POST_BUILD copy commands only run when those
# optional custom targets are explicitly built; the headless install does not
# build every script target. Installing the source files directly is reliable
# and keeps the module resources in the final GISBASE.
python3 - "$SRC_DIR/scripts/CMakeLists.txt" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
source = path.read_text()
replacements = [
    (
        """add_custom_command(
    TARGET d.polar
    POST_BUILD
    COMMAND
        \${CMAKE_COMMAND} -E make_directory
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/d.polar
    COMMAND
        \${CMAKE_COMMAND} -E copy \${CMAKE_CURRENT_SOURCE_DIR}/d.polar/ps_defs.eps
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/d.polar
)
install(
    DIRECTORY \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/d.polar
    DESTINATION \${GRASS_INSTALL_ETCDIR}
)
""",
        """# Install the static EPS prolog from source. The optional d.polar
# custom target is not part of the default headless build.
install(
    FILES \${CMAKE_CURRENT_SOURCE_DIR}/d.polar/ps_defs.eps
    DESTINATION \${GRASS_INSTALL_ETCDIR}/d.polar
)
"""
    ),
    (
        """add_custom_command(
    TARGET db.test
    POST_BUILD
    COMMAND
        \${CMAKE_COMMAND} -E make_directory
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/db.test
    COMMAND
        \${CMAKE_COMMAND} -E copy \${CMAKE_CURRENT_SOURCE_DIR}/db.test/test1
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/db.test
)
install(
    DIRECTORY \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/db.test
    DESTINATION \${GRASS_INSTALL_ETCDIR}
)
""",
        """# Install the test driver data directly from source.
install(
    FILES \${CMAKE_CURRENT_SOURCE_DIR}/db.test/test1
    DESTINATION \${GRASS_INSTALL_ETCDIR}/db.test
)
"""
    ),
    (
        """add_custom_command(
    TARGET i.band.library
    POST_BUILD
    COMMAND
        \${CMAKE_COMMAND} -E make_directory
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/i.band.library
    COMMAND
        \${CMAKE_COMMAND} -E copy
        \${CMAKE_CURRENT_SOURCE_DIR}/i.band.library/landsat.json
        \${CMAKE_CURRENT_SOURCE_DIR}/i.band.library/sentinel.json
        \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/i.band.library
)
install(
    DIRECTORY \${OUTDIR}/\${GRASS_INSTALL_ETCDIR}/i.band.library
    DESTINATION \${GRASS_INSTALL_ETCDIR}
)
""",
        """# Install band metadata directly from source, independent of optional
# script-target execution in headless builds.
install(
    FILES
        \${CMAKE_CURRENT_SOURCE_DIR}/i.band.library/landsat.json
        \${CMAKE_CURRENT_SOURCE_DIR}/i.band.library/sentinel.json
    DESTINATION \${GRASS_INSTALL_ETCDIR}/i.band.library
)
"""
    ),
]
for old, new in replacements:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"Expected exactly one matching upstream helper-data block, found {count}")
    source = source.replace(old, new, 1)
path.write_text(source)
print("Rewired d.polar, db.test, and i.band.library helper-data install rules to source files.")
PY

echo "== Configuring GRASS for Android ARM64 =="
CMAKE_ARGS=(
  -S "$SRC_DIR"
  -B "$BUILD_DIR"
  -G Ninja
  "-DCMAKE_TOOLCHAIN_FILE=$ANDROID_NDK_HOME/build/cmake/android.toolchain.cmake"
  "-DANDROID_ABI=$ABI"
  "-DANDROID_PLATFORM=$ANDROID_API"
  "-DANDROID_STL=c++_shared"
  "-DCMAKE_BUILD_TYPE=Release"
  "-DCMAKE_INSTALL_PREFIX=/opt/grass"
  "-DCMAKE_PREFIX_PATH=$GDAL_PREFIX"
  "-DGDAL_DIR=$GDAL_DIR"
  "-DGDAL_LIBRARY=$GDAL_PREFIX/lib/libgdal.so"
  "-Dgdal_share_dir=$GDAL_PREFIX/share"
  "-DPROJ_ROOT=$GDAL_PREFIX"
  "-DPROJ_INCLUDE_DIR=$GDAL_PREFIX/include"
  "-DPROJ_LIBRARY=$GDAL_PREFIX/lib/libproj.so"
  "-DSQLite3_INCLUDE_DIR=$GDAL_PREFIX/include"
  "-DSQLite3_LIBRARY=$GDAL_PREFIX/lib/libsqlite3.so"
  "-DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER"
  "-DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY"
  "-DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY"
  "-DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY"
  "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF"
  "-DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF"
  "-DWITH_X11=OFF"
  "-DWITH_OPENGL=OFF"
  "-DWITH_CAIRO=OFF"
  "-DWITH_LIBPNG=OFF"
  "-DWITH_SQLITE=ON"
  "-DWITH_POSTGRES=OFF"
  "-DWITH_MYSQL=OFF"
  "-DWITH_ODBC=OFF"
  "-DWITH_ZSTD=OFF"
  "-DWITH_BZLIB=OFF"
  "-DWITH_READLINE=OFF"
  "-DWITH_FREETYPE=OFF"
  "-DWITH_NLS=OFF"
  "-DWITH_FFTW=OFF"
  "-DWITH_CBLAS=OFF"
  "-DWITH_LAPACKE=OFF"
  "-DWITH_OPENMP=OFF"
  "-DWITH_LIBSVM=OFF"
  "-DWITH_TIFF=OFF"
  "-DWITH_NETCDF=OFF"
  "-DWITH_GEOS=ON"
  "-DWITH_PDAL=OFF"
  "-DWITH_LIBLAS=OFF"
  "-DWITH_LARGEFILES=ON"
  "-DWITH_DOCS=OFF"
  "-DWITH_DOCS_SITE=OFF"
  "-DWITH_GUI=OFF"
)
# The prefix ships the GEOS C headers and library but not a CMake config
# package, so bind the imported GEOS C target directly.
CMAKE_ARGS+=("-DGEOS_INCLUDE_DIR=$GDAL_PREFIX/include" "-DGEOS_LIBRARY=$GDAL_PREFIX/lib/libgeos_c.so")

cmake "${CMAKE_ARGS[@]}"
echo "== Building GRASS native libraries and processing modules =="
cmake --build "$BUILD_DIR" --parallel "$JOBS"

echo "== Installing into a relocatable staging bundle =="
mkdir -p "$INSTALL_ROOT"
DESTDIR="$INSTALL_ROOT" cmake --install "$BUILD_DIR"

INSTALLED_PREFIX="$INSTALL_ROOT/opt/grass"
GISBASE="$INSTALLED_PREFIX/lib/grass86"
if [[ ! -d "$GISBASE/bin" ]]; then
  echo "Expected GISBASE not found: $GISBASE" >&2
  find "$INSTALL_ROOT" -maxdepth 6 -type d -print | head -100
  exit 1
fi

for module in r.mapcalc r.in.gdal v.in.ogr v.buffer g.version; do
  if [[ ! -x "$GISBASE/bin/$module" ]]; then
    echo "Required GRASS module missing after build: $module" >&2
    exit 1
  fi
done

mkdir -p "$BUNDLE/opt/grass"
cp -a "$INSTALLED_PREFIX/." "$BUNDLE/opt/grass/"
BUNDLE_GISBASE="$BUNDLE/opt/grass/lib/grass86"
mkdir -p "$BUNDLE_GISBASE/lib" "$BUNDLE/opt/grass/share"

# Include all Android-target shared libraries from the prefix. A few GDAL
# dependencies are installed outside the prefix's top-level lib directory.
shopt -s nullglob
while IFS= read -r -d '' lib; do
  name="$(basename "$lib")"
  destination="$BUNDLE_GISBASE/lib/$name"
  if [[ -e "$destination" ]]; then
    if ! cmp -s "$lib" "$destination"; then
      echo "Conflicting shared library name in GDAL prefix: $name" >&2
      exit 1
    fi
  else
    cp -L --preserve=mode,timestamps "$lib" "$destination"
  fi
done < <(find "$GDAL_PREFIX" \( -type f -o -type l \) -name '*.so*' -print0)
CXX_RUNTIME="$NDK_SYSROOT/usr/lib/aarch64-linux-android/libc++_shared.so"
test -f "$CXX_RUNTIME"
install -m 755 "$CXX_RUNTIME" "$BUNDLE_GISBASE/lib/libc++_shared.so"

cp -a "$GDAL_PREFIX/share/gdal" "$BUNDLE/opt/grass/share/gdal"
cp -a "$GDAL_PREFIX/share/proj" "$BUNDLE/opt/grass/share/proj"

cat > "$BUNDLE/README-ANDROID.txt" <<'EOF'
GRASS GIS Android ARM64 Runtime
Version: 8.6.0
ABI: arm64-v8a
Minimum Android API: 24

This is a native processing runtime, not a standalone desktop GUI.
GRASS GIS was cross-compiled for Android using the Android NDK and the
Android ARM64 GDAL/PROJ prefix.

Runtime root: opt/grass
GISBASE: opt/grass/lib/grass86
Native libraries: opt/grass/lib/grass86/lib
GDAL data: opt/grass/share/gdal
PROJ data: opt/grass/share/proj

An Android host must extract this package to app-private storage, set
GISBASE, LD_LIBRARY_PATH, GDAL_DATA, PROJ_DATA and PROJ_LIB to the
extracted locations, and provide the app's Python 3.13 runtime for
GRASS Python scripts. The launcher/resource paths must be relocated
to the extraction directory by the host integration layer.
EOF

cat > "$BUNDLE/runtime-env.sh" <<'EOF'
#!/system/bin/sh
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/opt/grass"
GISBASE="$ROOT/lib/grass86"
export GISBASE
export PATH="$GISBASE/bin:$GISBASE/scripts:$PATH"
export LD_LIBRARY_PATH="$GISBASE/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export GDAL_DATA="$ROOT/share/gdal"
export PROJ_DATA="$ROOT/share/proj"
export PROJ_LIB="$PROJ_DATA"
export PYTHONPATH="$GISBASE/etc/python${PYTHONPATH:+:$PYTHONPATH}"
EOF
chmod 755 "$BUNDLE/runtime-env.sh"

echo "== Native architecture and dependency audit =="
python3 - "$BUNDLE" "$NDK_SYSROOT" <<'PY'
import pathlib, re, subprocess, sys
root = pathlib.Path(sys.argv[1])
sysroot = pathlib.Path(sys.argv[2])
gisbase = root / "opt/grass/lib/grass86"
libdir = gisbase / "lib"
native = []
for path in root.rglob("*"):
    if not path.is_file():
        continue
    try:
        with path.open("rb") as stream:
            if stream.read(4) == b"\x7fELF":
                native.append(path)
    except OSError:
        pass
if not native:
    raise SystemExit("No ELF binaries were staged")
packaged = {p.name for p in libdir.glob("*.so*")}
system_dirs = [
    sysroot / "usr/lib/aarch64-linux-android",
    sysroot / "usr/lib/aarch64-linux-android/24",
]
system = set()
for directory in system_dirs:
    if directory.exists():
        system.update(p.name for p in directory.glob("*.so*"))
system.update({
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libz.so", "libjnigraphics.so", "libEGL.so", "libGLESv1_CM.so",
    "libGLESv2.so", "libGLESv3.so", "libvulkan.so", "libOpenSLES.so",
    "libaaudio.so", "libnativewindow.so", "libsync.so"
})
missing = set()
for binary in native:
    header = subprocess.check_output(["readelf", "-h", str(binary)], text=True)
    if "AArch64" not in header:
        raise SystemExit(f"Wrong ELF architecture: {binary}")
    dynamic = subprocess.check_output(["readelf", "-d", str(binary)], text=True, stderr=subprocess.STDOUT)
    for name in re.findall(r"Shared library: \[(.*?)\]", dynamic):
        if name not in packaged and name not in system:
            missing.add((str(binary.relative_to(root)), name))
report = root / "native-dependency-report.txt"
report.write_text(
    f"ELF files checked: {len(native)}\n"
    f"Packaged shared-library names: {len(packaged)}\n"
    + "".join(f"MISSING: {binary} -> {dep}\n" for binary, dep in sorted(missing))
)
print(report.read_text())
if missing:
    raise SystemExit("Unresolved Android native dependencies found")
for module in ("r.mapcalc", "r.in.gdal", "v.in.ogr", "v.buffer", "g.version"):
    candidate = gisbase / "bin" / module
    if not candidate.is_file():
        raise SystemExit(f"Missing module in final bundle: {module}")
print(f"Validated {len(native)} Android ARM64 ELF files and core GRASS modules.")
PY

cat > "$BUNDLE/build-manifest.txt" <<EOF
GRASS_VERSION=$GRASS_VERSION
ANDROID_ABI=$ABI
ANDROID_API=$ANDROID_API
GDAL_VERSION=$("$GDAL_PREFIX/bin/gdal-config" --version 2>/dev/null || echo "3.12.4")
BUILD_TYPE=Release
GUI=OFF
DOCS=OFF
SQLITE=ON
GEOS=ON
OPENMP=OFF
EOF

mkdir -p "$RUNNER_TEMP/grass-artifacts"
tar --sort=name --owner=0 --group=0 --numeric-owner \
  -czf "$RUNNER_TEMP/grass-artifacts/grass-$GRASS_VERSION-android-$ABI-api$ANDROID_API.tar.gz" \
  -C "$BUNDLE" .
cp "$BUNDLE/native-dependency-report.txt" "$RUNNER_TEMP/grass-artifacts/"
cp "$BUNDLE/build-manifest.txt" "$RUNNER_TEMP/grass-artifacts/"
sha256sum "$RUNNER_TEMP/grass-artifacts/"* > "$RUNNER_TEMP/grass-artifacts/SHA256SUMS"

echo "== Build artifact summary =="
du -h "$RUNNER_TEMP/grass-artifacts/"*
find "$GISBASE/bin" -maxdepth 1 -type f -executable | wc -l | xargs echo "Installed executable/module count:"
