"""GRASS GIS 8.6 Android ARM64 raster-processing bridge for aGIS."""
import json
import math
import os
import re
import shutil
import sys
import tempfile


def run_grass_tool(tool, raster_path, options_json="{}", output_path="",
                   runtime_root="", native_library_dir=""):
    """Execute one GRASS raster module in a disposable project created from the DEM CRS."""
    options = json.loads(options_json) if isinstance(options_json, str) else dict(options_json or {})
    key = str(tool).strip()
    if not raster_path or not os.path.isfile(raster_path):
        raise ValueError("Select a readable, georeferenced input raster first.")
    if not output_path:
        raise ValueError("aGIS did not provide an output raster path.")

    gisbase = os.path.join(runtime_root, "opt", "grass", "lib", "grass86")
    required = ("g.version", "g.proj", "g.region", "r.external", "r.in.gdal", "r.out.gdal",
                "r.watershed", "r.fill.dir", "r.stream.extract", "r.slope.aspect",
                "r.relief", "r.geomorphon", "r.neighbors", "r.resamp.stats", "r.mapcalc")
    missing = [name for name in required if not os.path.isfile(os.path.join(gisbase, "bin", name))]
    if missing:
        raise RuntimeError("GRASS GIS runtime is incomplete; missing: " + ", ".join(missing))

    py_path = os.path.join(gisbase, "etc", "python")
    if py_path not in sys.path:
        sys.path.insert(0, py_path)

    share = os.path.join(runtime_root, "opt", "grass", "share")
    env = os.environ
    env["GISBASE"] = gisbase
    env["GRASS_CONFIG_DIR"] = os.path.join(os.path.dirname(runtime_root), "grass-config")
    os.makedirs(env["GRASS_CONFIG_DIR"], exist_ok=True)
    env["GDAL_DATA"] = os.path.join(share, "gdal")
    env["PROJ_DATA"] = os.path.join(share, "proj")
    env["PROJ_LIB"] = env["PROJ_DATA"]
    env["GRASS_MESSAGE_FORMAT"] = "plain"
    env["PATH"] = os.pathsep.join((os.path.join(gisbase, "bin"),
                                    os.path.join(gisbase, "scripts"),
                                    env.get("PATH", "")))

    from grass.script import setup
    setup.setup_runtime_env(gisbase, env=env)
    link_dirs = [os.path.join(gisbase, "lib")]
    if native_library_dir and os.path.isdir(native_library_dir):
        link_dirs.append(native_library_dir)
    if env.get("LD_LIBRARY_PATH"):
        link_dirs.append(env["LD_LIBRARY_PATH"])
    env["LD_LIBRARY_PATH"] = os.pathsep.join(link_dirs)
    plugin_dir = os.path.join(gisbase, "lib", "gdalplugins")
    if os.path.isdir(plugin_dir):
        env["GDAL_DRIVER_PATH"] = plugin_dir

    import grass.script as gs

    def number(name, default, low=None, high=None, integer=False):
        try:
            value = float(options.get(name, default))
        except (TypeError, ValueError):
            raise ValueError(name + " must be numeric.")
        if not math.isfinite(value) or (low is not None and value < low) or (high is not None and value > high):
            raise ValueError(name + " is outside its valid range.")
        if integer and int(value) != value:
            raise ValueError(name + " must be a whole number.")
        return int(value) if integer else value

    def boolean(name, default=True):
        value = options.get(name, default)
        return value if isinstance(value, bool) else str(value).strip().lower() in ("1", "true", "yes", "on")

    allowed = {
        "GRASS • Fill Sinks (D8)", "GRASS • Flow Direction (D8)",
        "GRASS • Flow Accumulation (MFD)", "GRASS • Stream Extraction",
        "GRASS • Topographic Wetness Index (TWI)", "GRASS • Watershed Basins",
        "GRASS • Slope", "GRASS • Aspect", "GRASS • Curvature", "GRASS • Hillshade",
        "GRASS • Geomorphons", "GRASS • Local Relief", "GRASS • Focal Statistics",
        "GRASS • Raster Calculator", "GRASS • Resample Statistics"
    }
    if key not in allowed:
        raise ValueError("Unsupported GRASS processing tool: " + key)

    output = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output), exist_ok=True)
    if os.path.exists(output):
        os.remove(output)
    work = tempfile.mkdtemp(prefix="agis_grass_", dir=os.path.dirname(output))
    gisdb = os.path.join(work, "grassdata")
    session = None
    linked = False
    module = ""
    outmap = "agis_result"
    outtype = "Float32"

    def run(name, **kwargs):
        kwargs.setdefault("quiet", True)
        kwargs.setdefault("overwrite", True)
        kwargs["env"] = session.env
        gs.run_command(name, **kwargs)

    try:
        # The input file defines the temporary GRASS project's CRS. r.external
        # avoids a second copy of multi-gigabyte DEMs; import is the fallback.
        gs.create_project(gisdb, "agis_job", filename=os.path.abspath(raster_path))
        session = setup.init(gisdb, location="agis_job", mapset="PERMANENT",
                             grass_path=gisbase, env=os.environ.copy())
        try:
            run("r.external", input=os.path.abspath(raster_path), output="agis_dem")
            linked = True
        except Exception:
            run("r.in.gdal", input=os.path.abspath(raster_path), output="agis_dem")
        run("g.region", raster="agis_dem")

        if key in ("GRASS • Fill Sinks (D8)", "GRASS • Flow Direction (D8)"):
            module = "r.fill.dir"
            fmt = str(options.get("format", "agnps")).lower()
            if fmt not in ("agnps", "grass", "answers"):
                raise ValueError("format must be agnps, grass or answers.")
            run(module, input="agis_dem", output="agis_filled", direction=outmap, format=fmt)
            if key == "GRASS • Fill Sinks (D8)":
                outmap, outtype = "agis_filled", "Float32"
            else:
                outtype = "Int32"

        elif key in ("GRASS • Flow Accumulation (MFD)",
                     "GRASS • Topographic Wetness Index (TWI)",
                     "GRASS • Watershed Basins"):
            module = "r.watershed"
            params = {"elevation": "agis_dem", "memory": number("memory", 256, 64, 2048, True),
                      "convergence": number("convergence", 5, 1, 10),
                      "flags": "m" if boolean("disk_memory", True) else ""}
            if key == "GRASS • Flow Accumulation (MFD)":
                params["accumulation"] = outmap
                params["flags"] += "a"  # positive contributing-cell values
            elif key == "GRASS • Topographic Wetness Index (TWI)":
                params["tci"] = outmap
            else:
                params["basin"] = outmap
                params["threshold"] = number("threshold", 1000, 1, 2147483647, True)
                outtype = "Int32"
            if not params["flags"]:
                del params["flags"]
            run(module, **params)

        elif key == "GRASS • Stream Extraction":
            module = "r.stream.extract"
            run(module, elevation="agis_dem", stream_raster=outmap,
                threshold=number("threshold", 1000, 1),
                stream_length=number("stream_length", 10, 0, 1000000, True),
                mexp=number("mexp", 0, 0, 10), d8cut=number("d8cut", 0, 0),
                memory=number("memory", 256, 32, 2048, True))
            outtype = "Int32"

        elif key in ("GRASS • Slope", "GRASS • Aspect", "GRASS • Curvature"):
            module = "r.slope.aspect"
            params = {"elevation": "agis_dem", "zscale": number("zscale", 1, 0.000001, 1000000)}
            if key == "GRASS • Slope":
                fmt = str(options.get("format", "degrees")).lower()
                if fmt not in ("degrees", "percent"):
                    raise ValueError("Slope format must be degrees or percent.")
                params.update(slope=outmap, format=fmt)
            elif key == "GRASS • Aspect":
                params.update(aspect=outmap, flags="n")  # azimuth clockwise from north
            else:
                measure = str(options.get("measure", "profile")).lower()
                if measure not in ("profile", "tangential"):
                    raise ValueError("Curvature measure must be profile or tangential.")
                params["pcurvature" if measure == "profile" else "tcurvature"] = outmap
            run(module, **params)

        elif key == "GRASS • Hillshade":
            module = "r.relief"
            run(module, input="agis_dem", output=outmap,
                altitude=number("altitude", 45, 0, 90), azimuth=number("azimuth", 315, 0, 360),
                zscale=number("zscale", 1, 0.000001, 1000000),
                scale=number("scale", 1, 0.000001, 1000000))
            outtype = "Int32"

        elif key == "GRASS • Geomorphons":
            module = "r.geomorphon"
            unit = str(options.get("distance_unit", "meters")).lower()
            if unit not in ("meters", "cells"):
                raise ValueError("distance_unit must be meters or cells.")
            params = {"elevation": "agis_dem", "forms": outmap,
                      "search": number("search", 300, 1), "skip": number("skip", 0, 0),
                      "flat": number("flat", 1, 0), "dist": number("dist", 0, 0),
                      "memory": number("memory", 256, 32, 2048, True)}
            if unit == "meters":
                params["flags"] = "m"
            run(module, **params)
            outtype = "Int32"

        elif key in ("GRASS • Local Relief", "GRASS • Focal Statistics"):
            module = "r.neighbors"
            default_size = 9 if key == "GRASS • Local Relief" else 3
            size = number("size", default_size, 1, 101, True)
            if size % 2 == 0:
                raise ValueError("Neighbourhood size must be odd (1–101).")
            method = str(options.get("method", "range" if key == "GRASS • Local Relief" else "average")).lower()
            method = {"mean": "average", "min": "minimum", "max": "maximum", "std": "stddev"}.get(method, method)
            if method not in ("average", "median", "mode", "minimum", "maximum", "range", "stddev", "sum", "count", "variance"):
                raise ValueError("Unsupported neighbourhood statistic: " + method)
            run(module, input="agis_dem", output=outmap, method=method, size=size)

        elif key == "GRASS • Raster Calculator":
            module = "r.mapcalc"
            expression = str(options.get("expression", "dem * 0.3048")).strip()
            if not expression:
                raise ValueError("Provide a raster expression, e.g. dem * 0.3048")
            expression = re.sub(r"\bdem\b", "agis_dem", expression, flags=re.IGNORECASE)
            run(module, expression=outmap + " = " + expression)

        elif key == "GRASS • Resample Statistics":
            module = "r.resamp.stats"
            resolution = number("resolution", 30, 0.0000001)
            method = str(options.get("method", "average")).lower()
            if method not in ("average", "median", "minimum", "maximum", "sum", "count", "variance"):
                raise ValueError("Unsupported resampling statistic: " + method)
            run("g.region", raster="agis_dem", res=resolution, flags="a")
            params = {"input": "agis_dem", "output": outmap, "method": method}
            if boolean("weighted", True):
                params["flags"] = "w"
            run(module, **params)

        run("r.out.gdal", input=outmap, output=output, format="GTiff", type=outtype,
            createopt="COMPRESS=DEFLATE,TILED=YES")
        if not os.path.isfile(output) or os.path.getsize(output) == 0:
            raise RuntimeError("GRASS did not create a valid output GeoTIFF.")
        return json.dumps({"kind": "raster", "path": output, "engine": "GRASS GIS 8.6.0",
                           "module": module, "linked_input": linked, "crs": "preserved"})
    except Exception as error:
        if isinstance(error, (ValueError, RuntimeError)):
            raise
        raise RuntimeError(key + " failed in GRASS GIS: " + str(error)) from error
    finally:
        if session is not None:
            try:
                session.finish()
            except Exception:
                pass
        shutil.rmtree(work, ignore_errors=True)
