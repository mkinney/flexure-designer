"""Compare coupon plates with the macOS reference and re-solve the recorded plate traces."""

import dataclasses
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import shapely
from shapely.geometry import Polygon

from flexure_designer_gen3.builder import coupon, coupon_geometry, indexer_plate, materials
from flexure_designer_gen3.builder.indexer import Brief, Request

out_dir = Path(sys.argv[1])
out_dir.mkdir()
reference = json.loads(Path(__file__).with_name("macos-reference.json").read_text())["coupon"]
build = coupon_geometry.coupon_part


def compare(name, part):
    polys = [Polygon(p[0], p[1:]) for p in reference[name]["rings"]]
    assert len(polys) == 1
    ref = polys[0]
    print(name, part.geom_type,
          "ref hash ok", hashlib.sha256(ref.wkt.encode()).hexdigest() == reference[name]["sha256"],
          "same bytes", part.wkt == ref.wkt,
          "equals_exact 1e-9", bool(shapely.equals_exact(part.normalize(), ref.normalize(), 1e-9)),
          "symdiff area", part.symmetric_difference(ref).area,
          "hausdorff", part.boundary.hausdorff_distance(ref.boundary),
          "area diff", part.area - ref.area, flush=True)
    (out_dir / f"{name}.wkt").write_text(ref.wkt)


captured = {}


def capture(*args, **kwargs):
    captured["part"] = build(*args, **kwargs)
    return captured["part"]


coupon_geometry.coupon_part = capture
for name in ("serpentine", "parallel_guide"):
    with tempfile.TemporaryDirectory() as d:
        coupon.write_kit(name, d + "/kit", measurements_base=d + "/meas", force=True)
    compare(name, captured["part"].part)
coupon_geometry.coupon_part = build
Indicator, Tab = coupon_geometry.IndicatorSpec, coupon_geometry.TabSpec
for name, t, depth, defl, drive, tab in (
    ("aikoh", 1.9, 12.0, 1.0, "tab", dataclasses.replace(Tab(), shims_mm=(0.3, 0.6))),
    ("display", 0.5, 8.0, 2.0, "screw", Tab()),
):
    comp = coupon.set_flexure_thickness(
        materials.with_material(coupon.load_recipe_composition("compound_reducer_v1"), "pla"),
        t, depth)
    compare(name, build(comp, rated_deflection_mm=defl, tab=tab, attach="input",
                        indicator=Indicator(), drive=drive, base="plate", plate_margin_mm=18.0).part)

cases = {family: Request(family=family) for family in indexer_plate.FAMILIES}
wide = Request(family="wide", brief=Brief(width_error_mm=0.015))
cases["wide+0.015"] = indexer_plate.width_case(wide, 0.015)
cases["wide-0.015"] = indexer_plate.width_case(wide, -0.015)
fresh = {}
for name, req in cases.items():
    recorded = json.loads((indexer_plate.EXAMPLES / f"{name}.json").read_text())
    for level in (1, 2):
        new, old = indexer_plate.compute(req, level), recorded[level - 1]
        fresh[f"{name}-{level}"] = new
        line = f"{name} L{level} resolved {new['resolved']}/{old['resolved']} {new['reason']} " \
               f"nodes {new['nodes']}/{old['nodes']} elements {new['elements']}/{old['elements']}"
        if len(new["samples"]) == len(old["samples"]):
            for key in ("force_n", "stress_mpa", "peak_stress_mpa"):
                a = [s[key] for s in new["samples"]]
                b = [s[key] for s in old["samples"]]
                line += f" {key} maxdiff {max(abs(x - y) for x, y in zip(a, b)):.3g}" \
                        f" of {max(map(abs, b)):.4g}"
        print(line, flush=True)
        (out_dir / "fresh.json").write_text(json.dumps(fresh))
