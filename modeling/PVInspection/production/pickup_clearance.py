"""Read-only Blender check of Pickup02 front steering and hinged doors, in metres.

Run on the assembled, closed, wheels-straight scene. No mesh, animation or
object transform is written back to Blender. Bounds are intersections of
triangle bounding boxes, not penetration depths. The checks below are discrete
surface intersections, not a guarantee of continuous volumetric clearance.
"""
from pathlib import Path
from collections import defaultdict
from math import radians, cos, sin
import json
import re

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree


OUT = Path(__file__).resolve().parents[3] / ".cache/pickup02/bed/clearance.json"


def name(obj):
    return re.sub(r"\.\d+$", "", obj.name)


class Soup:
    """Combine triangulated mesh instances, retaining a triangle to part lookup."""
    def __init__(self, objects, pivot=None):
        self.pivot = np.array(pivot.matrix_world.translation if pivot else (0., 0., 0.))
        self.labels = []
        vs, ts, offset = [], [], 0
        for ob in objects:
            if ob.type != 'MESH' or len(ob.data.polygons) == 0:
                continue
            mesh = ob.data
            mesh.calc_loop_triangles()
            v = np.empty(len(mesh.vertices)*3, dtype=np.float32)
            mesh.vertices.foreach_get('co', v)
            t = np.empty(len(mesh.loop_triangles)*3, dtype=np.int32)
            mesh.loop_triangles.foreach_get('vertices', t)
            m = np.asarray(ob.matrix_world)
            vs.append(v.reshape(-1,3) @ m[:3,:3].T + m[:3,3])
            ts.append(t.reshape(-1,3) + offset)
            self.labels.extend([name(ob)] * len(mesh.loop_triangles))
            offset += len(mesh.vertices)
        self.vertices = np.concatenate(vs)
        self.tri = np.concatenate(ts)
        self.faces = self.tri.tolist()

    def pose(self, angle=0):
        c, s = cos(radians(angle)), sin(radians(angle))
        m = np.array(((c,s,0.),(-s,c,0.),(0.,0.,1.)))
        v = (self.vertices - self.pivot) @ m + self.pivot if angle else self.vertices
        tree = BVHTree.FromPolygons(v.tolist(), self.faces, all_triangles=True)
        return self, v, tree


def contacts(a, b):
    """Return raw triangle pair counts and conservative world-space contact bounds."""
    sa, va, ta = a
    sb, vb, tb = b
    pairs = ta.overlap(tb)
    out = {}
    if not pairs:
        return out
    ij = np.array(pairs)
    ps = va[sa.tri[ij[:,0]]]
    qs = vb[sb.tri[ij[:,1]]]
    lo = np.maximum(ps.min(axis=1), qs.min(axis=1))
    hi = np.minimum(ps.max(axis=1), qs.max(axis=1))
    groups = defaultdict(list)
    for k, (i,j) in enumerate(pairs):
        groups[sa.labels[i] + " / " + sb.labels[j]].append(k)
    for key, ids in sorted(groups.items()):
        out[key] = [len(ids), lo[ids].min(axis=0).round(5).tolist(),
                    hi[ids].max(axis=0).round(5).tolist()]
    return out


def summarize(rows):
    """All hit angles per part pair, reduced to contiguous sampled intervals."""
    angles = sorted(rows)
    step = angles[1]-angles[0]
    pairs = defaultdict(list)
    for a in angles:
        for pair in rows[a]:
            track = pairs[pair]
            if track and track[-1][1] == a-step:
                track[-1][1] = a
            else:
                track.append([a, a])
    return dict(sorted(pairs.items()))


def main():
    bpy.context.view_layer.update()
    groups, moving = {}, set()
    for tag in ('Door_FL','Door_RL','Door_FR','Door_RR','Knuckle_FL','Knuckle_FR'):
        root = bpy.data.objects[tag]
        obs = root.children_recursive
        moving.update(obs)
        groups[tag] = Soup(obs, root)
    body = Soup([o for o in bpy.context.scene.objects if o not in moving]).pose()
    report = dict(source=bpy.data.filepath, mtime=Path(bpy.data.filepath).stat().st_mtime,
                  metre_bounds="pair count, bbox min, bbox max, not penetration depth",
                  degrees="steer signed Blender Z; doors outward, left -Z, right +Z; adjacent keys front,rear",
                  sampling={"steering": [-30,30,1], "doors": [0,54,2]},
                  pivots={k:v.pivot.tolist() for k,v in groups.items()},
                  summary={}, steering={}, doors={}, adjacent={})
    for side, sign in (('L',-1),('R',1)):
        key = 'Knuckle_F'+side
        wheel = groups[key]
        steering = {a:contacts(wheel.pose(a),body) for a in range(-30,31)}
        report["steering"][key] = steering
        hits = summarize(steering)
        # Only disregard the hub connecting to the half-shaft for the usable steering range.
        assembly_joint = 'BrakeDisc_F'+side+' / Axle'
        first_hit = next((a for a in range(31) if any(
            k != assembly_joint for d in (-a,a) for k in steering[d])),31)
        clearance = first_hit-1 if first_hit else None
        report["summary"][key] = dict(symmetric_sample_limit_excl_hub=clearance,
                                      all_contacts=hits)
        print(key, "symmetric sampled limit excluding brake disc/axle", clearance,
              "degrees; other contacts", {k:v for k,v in hits.items() if k != assembly_joint}, flush=True)
        f, r = 'Door_F'+side, 'Door_R'+side
        def poses(tag):
            by_angle = {}
            report["doors"][tag] = col = {}
            for a in range(0,55,2):
                pose = by_angle[a] = groups[tag].pose(a*sign)
                col[a] = contacts(pose,body)
            report["summary"][tag] = summarize(col)
            print(tag, "raw touching pairs at 0, 2, 12, 30, 54 degrees",
                  [len(col[a]) for a in (0,2,12,30,54)], flush=True)
            return by_angle
        front, rear = poses(f), poses(r)
        report["adjacent"][side] = joint = {}
        for a, fa in front.items():
            for b, rb in rear.items():
                hit = contacts(fa,rb)
                if hit:
                    joint[f'{a},{b}'] = hit
        hard = {'Stamped door','Door inside','Jamb','Door return','Side window'}
        hits = [k for k, row in joint.items() if any(set(p.split(' / ')) <= hard for p in row)]
        report["summary"]["adjacent_"+side] = dict(
            n_samples=len(front)*len(rear), n_hits=len(joint), hard_panel_hits=hits)
        print(side, "adjacent contacts", len(joint), "of", len(front)*len(rear),
              "including hard panels", len(hits), flush=True)
        del front, rear
    OUT.parent.mkdir(exist_ok=True,parents=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Contact report", OUT, flush=True)


if __name__ == '__main__':
    main()
