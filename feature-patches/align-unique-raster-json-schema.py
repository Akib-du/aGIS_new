#!/usr/bin/env python3
"""Adapt the Unique Values patch's native JSON anchor to the current bandCount schema."""

from pathlib import Path

patch = Path("feature-patches/add-raster-unique-values-renderer.py")
if not patch.is_file():
    raise SystemExit("Decoded raster Unique Values patch script is missing")

source = patch.read_text(encoding="utf-8")
slashes = "\\" * 2
old = '<< outH << ",' + slashes + '"minValue' + slashes + '":'
new = (
    '<< outH << ",' + slashes + '"bandCount' + slashes + '":"'
    + ' << bands << ",' + slashes + '"minValue' + slashes + '":'
)
count = source.count(old)
if count != 2:
    raise SystemExit(
        f"Unique Values patch JSON schema adapter: expected two matching old/new anchors, found {count}"
    )

source = source.replace(old, new)
if source.count('bandCount') < 2 or source.count('<< bands <<') != 2:
    raise SystemExit("Unique Values patch JSON adapter did not preserve bandCount in both JSON blocks")

patch.write_text(source, encoding="utf-8")
compile(source, str(patch), "exec")
print("Adapted both GDAL JSON anchors to preserve the existing bandCount field.")
