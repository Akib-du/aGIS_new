#!/usr/bin/env python3
"""Prepare a slim, dependency-audited GRASS GIS runtime asset for aGIS."""
from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess
import tarfile
import tempfile
import zipfile
import re

CORE_MODULES = (
    "g.version", "g.proj", "g.region", "r.external", "r.in.gdal", "r.out.gdal",
    "r.watershed", "r.water.outlet", "r.fill.dir", "r.stream.extract",
    "r.slope.aspect", "r.relief", "r.geomorphon", "r.neighbors",
    "r.resamp.stats", "r.mapcalc", "r.univar",
)
ANDROID_SYSTEM = {
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libz.so", "libjnigraphics.so", "libEGL.so", "libGLESv1_CM.so",
    "libGLESv2.so", "libGLESv3.so", "libvulkan.so", "libOpenSLES.so",
    "libaaudio.so", "libnativewindow.so", "libsync.so", "libstdc++.so",
}


def safe_extract_tar(archive: tarfile.TarFile, destination: pathlib.Path) -> None:
    root = destination.resolve()
    for member in archive.getmembers():
        name = pathlib.PurePosixPath(member.name)
        if name.is_absolute() or ".." in name.parts:
            raise RuntimeError(f"Unsafe path in GRASS runtime tarball: {member.name}")
        target = (destination / pathlib.Path(*name.parts)).resolve()
        if target != root and root not in target.parents:
            raise RuntimeError(f"Tar path escapes staging directory: {member.name}")
        if member.issym() or member.islnk() or member.isdev():
            raise RuntimeError(f"Unexpected link/device entry in GRASS package: {member.name}")
    archive.extractall(destination)


def elf_needed(path: pathlib.Path) -> tuple[bool, list[str]]:
    with path.open("rb") as stream:
        if stream.read(4) != b"\x7fELF":
            return False, []
    header = subprocess.check_output(["readelf", "-h", str(path)], text=True)
    if "AArch64" not in header:
        raise RuntimeError(f"Non-AArch64 ELF in Android runtime: {path}")
    dynamic = subprocess.check_output(["readelf", "-d", str(path)], text=True, stderr=subprocess.STDOUT)
    needed = re.findall(r"Shared library: \[(.*?)\]", dynamic)
    return True, needed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("artifact_dir", type=pathlib.Path)
    parser.add_argument("assets_dir", type=pathlib.Path)
    parser.add_argument("jni_libs_dir", type=pathlib.Path)
    args = parser.parse_args()

    artifact_dir = args.artifact_dir.resolve()
    assets_dir = args.assets_dir.resolve()
    jni_dir = args.jni_libs_dir.resolve()
    assets_dir.mkdir(parents=True, exist_ok=True)
    if not jni_dir.is_dir():
        raise SystemExit(f"GDAL Android JNI library directory not prepared: {jni_dir}")

    archives = sorted(artifact_dir.glob("grass-8.6.0-android-arm64-v8a-api24.tar.gz"))
    if len(archives) != 1:
        raise SystemExit(f"Expected one GRASS runtime tarball, found {len(archives)} in {artifact_dir}")

    with tempfile.TemporaryDirectory(prefix="agis-grass-slim-") as temp:
        stage = pathlib.Path(temp)
        with tarfile.open(archives[0], "r:gz") as archive:
            safe_extract_tar(archive, stage)

        prefix = stage / "opt" / "grass"
        gisbase = prefix / "lib" / "grass86"
        libdir = gisbase / "lib"
        if not gisbase.is_dir() or not libdir.is_dir():
            raise SystemExit(f"GRASS GISBASE layout is invalid: {gisbase}")

        for module in CORE_MODULES:
            candidate = gisbase / "bin" / module
            if not candidate.is_file():
                raise SystemExit(f"Required GRASS module missing: {module}")

        # Reuse GDAL/PROJ/GEOS/SQLite dependencies already packaged by aGIS.
        # Keep GRASS-specific libraries to avoid hundreds of MB of duplication.
        removed = []
        for entry in list(libdir.iterdir()):
            if entry.name == "gdalplugins":
                continue
            if entry.is_file() and entry.name.startswith("libgrass_"):
                continue
            if entry.is_file() and (entry.name.endswith(".so") or ".so." in entry.name):
                removed.append(entry.name)
                entry.unlink()

        grass_libraries = sorted(p for p in libdir.glob("libgrass_*.so*") if p.is_file())
        if len(grass_libraries) < 30:
            raise SystemExit(f"Only {len(grass_libraries)} GRASS shared libraries remain after pruning")

        packaged_names = {p.name for p in jni_dir.glob("*.so*") if p.is_file()}
        packaged_names.update(p.name for p in grass_libraries)
        packaged_names.add("libgdal.so")  # supplied through the app's GDAL CMake target
        staged_elf = []
        for path in prefix.rglob("*"):
            if path.is_file():
                is_elf, _ = elf_needed(path)
                if is_elf:
                    staged_elf.append(path)

        unresolved = []
        checked_edges = 0
        for binary in staged_elf:
            _, needed = elf_needed(binary)
            for dependency in needed:
                checked_edges += 1
                if dependency not in packaged_names and dependency not in ANDROID_SYSTEM:
                    unresolved.append((str(binary.relative_to(stage)), dependency))
        if unresolved:
            detail = "\n".join(f"{binary} -> {dependency}" for binary, dependency in unresolved)
            raise SystemExit("GRASS runtime has dependencies not supplied by aGIS:\n" + detail)

        output = assets_dir / "grass-runtime.zip"
        if output.exists():
            output.unlink()
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                             compresslevel=6, allowZip64=True) as zf:
            for path in sorted(prefix.rglob("*")):
                relative = path.relative_to(stage).as_posix()
                if path.is_dir():
                    zf.writestr(relative.rstrip("/") + "/", "")
                elif path.is_file():
                    info = zipfile.ZipInfo(relative)
                    info.compress_type = zipfile.ZIP_DEFLATED
                    info.external_attr = (path.stat().st_mode & 0xFFFF) << 16
                    with path.open("rb") as source, zf.open(info, "w") as target:
                        shutil.copyfileobj(source, target, length=1024 * 1024)

        with zipfile.ZipFile(output, "r") as zf:
            bad = zf.testzip()
            if bad:
                raise SystemExit(f"Generated GRASS runtime asset has a corrupt member: {bad}")
            names = set(zf.namelist())
            for module in CORE_MODULES:
                expected = f"opt/grass/lib/grass86/bin/{module}"
                if expected not in names:
                    raise SystemExit(f"Runtime asset omitted required module: {module}")
            for library in grass_libraries:
                expected = f"opt/grass/lib/grass86/lib/{library.name}"
                if expected not in names:
                    raise SystemExit(f"Runtime asset omitted GRASS library: {library.name}")

        report = assets_dir / "grass-runtime-build-report.txt"
        report.write_text(
            "GRASS_VERSION=8.6.0\n"
            "ANDROID_ABI=arm64-v8a\n"
            "ANDROID_API=24\n"
            f"GRASS_SHARED_LIBRARIES={len(grass_libraries)}\n"
            f"ELF_FILES_AUDITED={len(staged_elf)}\n"
            f"DEPENDENCY_EDGES_AUDITED={checked_edges}\n"
            f"UNRESOLVED_DEPENDENCIES={len(unresolved)}\n"
            f"DEDUPLICATED_PREFIX_LIBRARIES={len(removed)}\n"
            f"RUNTIME_ASSET_BYTES={output.stat().st_size}\n"
            "GDAL_PROJ_GEOS_SQLITE_RUNTIME=REUSED_FROM_AGIS_JNILIBS\n"
        )
        print(report.read_text())
        print("Removed duplicate shared libraries:", ", ".join(removed))
        print(f"Prepared slim GRASS runtime asset: {output} ({output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
