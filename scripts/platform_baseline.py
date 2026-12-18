"""Dump the geometry behind the pinned indexer and coupon hashes on this platform."""

import dataclasses
import hashlib
import json
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy
import scipy
import shapely

from flexure_designer_gen3.builder import coupon, coupon_geometry, indexer_plate, materials
from flexure_designer_gen3.builder.indexer import Brief, Request, profile, size

HERE = Path(indexer_plate.__file__)
OLD = "5770b57"  # last commit before realized_mesh.py changed


def rings(poly):
    polys = getattr(poly, "geoms", [poly])
    return [[list(map(list, r.coords)) for r in (p.exterior, *p.interiors)] for p in polys]


def signature(plate, options, mesh_bytes):
    key = hashlib.sha256(plate.normalize().wkb)
    key.update(json.dumps(options, sort_keys=True).encode())
    key.update(HERE.with_name("plane_motion.py").read_bytes())
    key.update(mesh_bytes)
    return key.hexdigest()


out = {
    "platform": platform.platform(),
    "machine": platform.machine(),
    "python": sys.version,
    "numpy": numpy.__version__,
    "scipy": scipy.__version__,
    "shapely": shapely.__version__,
    "geos": shapely.geos_version_string,
    "indexer": {},
    "coupon": {},
}
new_mesh = HERE.with_name("realized_mesh.py").read_bytes()
old_mesh = subprocess.check_output(
    ["git", "show", f"{OLD}:src/flexure_designer_gen3/builder/realized_mesh.py"]
)
cases = {family: Request(family=family) for family in indexer_plate.FAMILIES}
wide = Request(family="wide", brief=Brief(width_error_mm=0.015))
cases["wide+0.015"] = indexer_plate.width_case(wide, 0.015)
cases["wide-0.015"] = indexer_plate.width_case(wide, -0.015)
for name, req in cases.items():
    plate, options, current = indexer_plate.inputs(req)
    recorded = json.loads((indexer_plate.EXAMPLES / f"{name}.json").read_text())[0]["signature"]
    out["indexer"][name] = {
        "recorded": recorded,
        "current": current,
        "old_source": signature(plate, options, old_mesh),
        "options": options,
        "outline": rings(plate.normalize()),
        "raw_outline": rings(profile(size(req))[0]),
    }
    r = out["indexer"][name]
    print(name, "old source matches recorded:", r["old_source"] == recorded)

captured = {}
build = coupon_geometry.coupon_part


def capture(*args, **kwargs):
    captured["part"] = build(*args, **kwargs)
    return captured["part"]


def keep(name, part):
    digest = hashlib.sha256(part.wkt.encode()).hexdigest()
    out["coupon"][name] = {"sha256": digest, "rings": rings(part)}
    print(name, digest)


coupon_geometry.coupon_part = capture
for name in ("serpentine", "parallel_guide"):
    with tempfile.TemporaryDirectory() as d:
        coupon.write_kit(name, d + "/kit", measurements_base=d + "/meas", force=True)
    keep(name, captured["part"].part)
coupon_geometry.coupon_part = build

Indicator, Tab = coupon_geometry.IndicatorSpec, coupon_geometry.TabSpec
for name, t, depth, defl, drive, tab in (
    ("aikoh", 1.9, 12.0, 1.0, "tab", dataclasses.replace(Tab(), shims_mm=(0.3, 0.6))),
    ("display", 0.5, 8.0, 2.0, "screw", Tab()),
):
    comp = coupon.set_flexure_thickness(
        materials.with_material(coupon.load_recipe_composition("compound_reducer_v1"), "pla"),
        t, depth)
    keep(name, build(comp, rated_deflection_mm=defl, tab=tab, attach="input",
                     indicator=Indicator(), drive=drive, base="plate", plate_margin_mm=18.0).part)

Path(sys.argv[1]).write_text(json.dumps(out))
