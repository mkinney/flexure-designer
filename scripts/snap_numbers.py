"""Print the snap stress numbers and what the stress pass costs."""
import json
import time
from pathlib import Path

import flexure_designer_gen3.builder  # noqa: F401
from flexure_designer_gen3.builder import bistable_toggle as bt
from flexure_designer_gen3.builder.composition import composition_from_dict

spent = [0.0]
real = bt._path_report


def timed(*a, **k):
    t = time.perf_counter()
    try:
        return real(*a, **k)
    finally:
        spent[0] += time.perf_counter() - t


bt._path_report = timed
switch = composition_from_dict(json.loads(
    Path("examples/plywood-bistable-switch-3mm.flexure.json").read_text()
)["designs"][0]["data"]["composition"])
for name, comp in (("toggle", bt.build_bistable_toggle()), ("switch", switch)):
    for steps in (240, 600):
        spent[0] = 0.0
        t = time.perf_counter()
        v = bt.verify_bistable(comp, max_arc_steps=steps)
        print("NUM", name, steps, f"total {time.perf_counter() - t:.1f}s stress {spent[0]:.2f}s",
              json.dumps(v.to_dict()), flush=True)
