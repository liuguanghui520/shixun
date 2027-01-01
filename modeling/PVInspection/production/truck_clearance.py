"""Sample Cleaner10 in Blender without saving edits. Uses pickup_clearance.py.

Front steering uses world Z, doors open outward, scene frames 1..101 drive
the washer. Static and moving parts within WashSystem are never tested against
each other. A reported box bounds touching triangles, not penetration depth.
No continuous or volumetric clearance is inferred from the discrete BVH tests.
"""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve()
OUT = HERE.parents[3] / ".cache/cleaner10/clearance.json"
sys.path.insert(0, str(HERE.parent))
old_cache = sys.dont_write_bytecode
try:
    sys.dont_write_bytecode = True
    from pickup_clearance import Soup, contacts, summarize
finally:
    sys.path.pop(0)
    sys.dont_write_bytecode = old_cache


def main(scene):
    scene.frame_set(1)
    obs = scene.objects
    group = {key: obs[key] for key in ("Door_FL","Door_FR","Knuckle_FL","Knuckle_FR")}
    wash = set(obs["WashSystem"].children_recursive)
    arm = set(obs["PV10_Slide"].children_recursive)
    assert arm < wash and obs["PV10_Brush_Roll"] in arm
    hinges = {o for g in group.values() for o in g.children_recursive}
    # Fixed vehicle includes the mirrors, lights and chassis. Include the fixed
    # washer parts (tanks, pump, rails) only when sweeping steering and doors.
    vehicle = [o for o in obs if o not in hinges and o not in wash]
    body = Soup(vehicle).pose()
    fixed = Soup(vehicle + sorted(wash-arm, key=lambda o:o.name)).pose()
    report = dict(source=bpy.data.filepath, mtime=Path(bpy.data.filepath).stat().st_mtime,
                  units="metres, positive outward door degrees, signed steering Z degrees",
                  hits="number of triangle pairs, bbox minimum, bbox maximum",
                  summary={}, sweep={}, arm={}, arm_sweep={})
    poses = []
    for key, root in group.items():
        hinged = Soup(root.children_recursive, root)
        sign = -1 if key == "Door_FL" else 1
        rows = report["sweep"][key] = {}
        for angle in (range(0,55,2) if key.startswith("Door") else range(-18,19)):
            pose = hinged.pose(sign * angle)
            rows[angle] = contacts(pose, fixed)
            # Keep narrow-phase structures for the doors. The wheel envelope
            # can be reduced to three test positions when far from the arm.
            if key.startswith("Door") or angle in (-18,0,18):
                poses.append((key, angle, pose, pose[1].min(axis=0), pose[1].max(axis=0)))
        summary = report["summary"][key] = summarize(rows)
        print(key, summary, flush=True)
    moved = []
    for frame in range(1,102,5):
        scene.frame_set(frame)
        moved.append(tuple(obs["PV10_Brush_Roll"].matrix_world.translation))
        boom = Soup(sorted(arm,key=lambda o:o.name)).pose()
        report["arm"][frame] = contacts(boom, body)
        lo, hi = boom[1].min(axis=0), boom[1].max(axis=0)
        for key, angle, pose, low, high in poses:
            if np.any(high < lo) or np.any(low > hi):
                continue
            row = contacts(boom, pose)
            if row:
                report["arm_sweep"][f"{frame},{key},{angle}"] = row
    assert np.linalg.norm(np.ptp(moved,axis=0)) > .1, "Brush carriage was stationary"
    report["brush_centres"] = moved
    report["summary"]["arm"] = summarize(report["arm"])
    print("Arm vs chassis/cab", report["summary"]["arm"],
          "arm vs moving doors/wheels", len(report["arm_sweep"]), flush=True)
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1),encoding="utf-8")
    print("Contact report", OUT)


if __name__ == "__main__":
    scene = bpy.context.scene
    initial = scene.frame_current
    try:
        main(scene)
    finally:
        scene.frame_set(initial)
