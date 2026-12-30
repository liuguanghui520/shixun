"""Repair01 | static-contact audit in pickup coordinates. Requires Blender + NumPy.

Usage: checker = contact.Checker(); checker.check(vertices, triangular_indices)
Reports *intersecting triangle pairs*, including coincident surfaces if the Blender
BVH reports them. This is not a swept-volume, containment, or clearance proof.
Each pose is expressed in metres, pickup +X right, +Y forward, +Z upward.
The hidden upper lock insert is omitted. The replacement rotor/housing and
moving arm must be checked against one another separately by the assembler.
"""
import importlib.util
import json
import struct
from pathlib import Path
from functools import lru_cache

import bpy
from mathutils import Matrix, Quaternion
from mathutils.bvhtree import BVHTree
import numpy as np

S = Path(__file__).resolve().parents[2]
PICKUP = S.parent / "PVInspection/Pickup02/model/Pickup02.glb"
MIRROR = S / "Source/heliostat01.py"
P01 = (8.18, -168.55)
H00000 = (9.6, -166.65)


@lru_cache(maxsize=1)
def get_body():
    """Full original GLB node hierarchy, closed truck. Returns read-only arrays."""
    blob = PICKUP.read_bytes()
    magic, version, total, n, typ = struct.unpack_from("<4sIII4s", blob)
    assert (magic, version, total, typ) == (b"glTF", 2, len(blob), b"JSON")
    g = json.loads(blob[20:20+n])
    assert blob[24+n:28+n] == b"BIN\x00"

    def read(index):
        a = g["accessors"][index]
        v = g["bufferViews"][a["bufferView"]]
        assert "sparse" not in a and v["buffer"] == 0
        dtype = np.dtype({5121:"u1", 5123:"<u2", 5125:"<u4", 5126:"<f4"}[a["componentType"]])
        width = {"VEC3":3, "SCALAR":1}[a["type"]]
        stride = v.get("byteStride", width*dtype.itemsize)
        offset = 28 + n + v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.ndarray((a["count"], width), dtype, blob, offset, (stride, dtype.itemsize))

    verts, faces = [], []
    offset = 0

    def visit(idx, parent):
        nonlocal offset
        node = g["nodes"][idx]
        if "matrix" in node:
            m = np.array(node["matrix"]).reshape(4, 4).T
        else:
            x,y,z,w = node.get("rotation", (0,0,0,1))
            m = np.array(Matrix.LocRotScale(node.get("translation", (0,0,0)),
                                          Quaternion((w,x,y,z)), node.get("scale", (1,1,1))))
        world = parent @ m
        if "mesh" in node:
            for prim in g["meshes"][node["mesh"]]["primitives"]:
                assert prim.get("mode", 4) == 4 and "skin" not in node
                p = read(prim["attributes"]["POSITION"]) @ world[:3,:3].T + world[:3,3]
                t = read(prim["indices"]).reshape(-1, 3).astype(np.int32)
                assert t.min() >= 0 and t.max() < len(p)
                if np.linalg.det(world[:3,:3]) < 0:
                    t = t[:,(0,2,1)]
                verts.append(p[:,(0,2,1)] * (1.,-1.,1.))
                faces.append(t + offset)
                offset += len(p)
        for child in node.get("children", []):
            visit(child, world)
    for root in g["scenes"][g.get("scene",0)]["nodes"]:
        visit(root, np.eye(4))

    v = np.ascontiguousarray(np.concatenate(verts), dtype=np.float32)
    f = np.ascontiguousarray(np.concatenate(faces), dtype=np.int32)
    assert len(f) == 493695 and np.isfinite(v).all()
    v.flags.writeable = f.flags.writeable = False
    return v,f


@lru_cache(maxsize=1)
def get_station():
    """Build the local LOD0 horizontal H00000 mesh without touching the scene."""
    spec = importlib.util.spec_from_file_location("_contact_heliostat01", MIRROR)
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    class Extract(h._Kit):
        def __init__(self):
            super().__init__(None, None, 0)
            self.removed, self.verts, self.tris = [], [], []
            self.offset = 0

        def pin(self, key, c, axis, r, length, *args, **kw):
            if key == "steel" and tuple(c)==(139,-336,1646) and (r,length)==(9,5):
                self.removed.append("upper pin")
                return
            super().pin(key, c, axis, r, length, *args, **kw)

        def panel(self, key, c, size, *args, **kw):
            if key == "black" and tuple(c)==(139,-342,1646) and tuple(size)==(3,11,2):
                self.removed.append("upper slot")
                return
            super().panel(key, c, size, *args, **kw)

        def finish(self, name):
            if not self.faces:
                return
            # The mesh is temporary and unlinked. Blender triangulates cap faces.
            m = bpy.data.meshes.new("Repair01_Audit")
            try:
                points = np.asarray(self.v, dtype=np.float32)*.001
                m.from_pydata(points.tolist(), [], self.faces)
                m.update()
                m.calc_loop_triangles()
                faces = np.empty((len(m.loop_triangles),3), np.int32)
                m.loop_triangles.foreach_get("vertices",faces.ravel())
                self.tris.append(faces+self.offset)
                self.verts.append(points)
                self.offset += len(points)
                self._new()
            finally:
                bpy.data.meshes.remove(m)

    kit = Extract()
    h._pedestal(kit)
    h._controller(kit)
    h._elevation(kit)
    for x in h.BENTS:
        h._truss(kit,x)
    kit.finish("Dish_Trusses")
    h._purlins(kit)
    kit.finish("Dish_Rack")
    h._aperture(kit)
    assert kit.removed == ["upper pin","upper slot"], kit.removed
    v = np.concatenate(kit.verts)
    f = np.concatenate(kit.tris)
    assert len(f) and 0 <= f.min() and f.max() < len(v)
    v.flags.writeable = f.flags.writeable = False
    return v,f


def get_station_body(pickup=P01, mirror=H00000):
    """West-facing truck. Site +north is truck +X, site +east is truck -Y."""
    v,f = get_station()
    a = np.empty_like(v)
    a[:,0] = v[:,1]+(mirror[1]-pickup[1])
    a[:,1] = -v[:,0]+(pickup[0]-mirror[0])
    a[:,2] = v[:,2]
    return a,f


def _bounds(v,t):
    a,b,c = (v[i] for i in t.T)
    return (
        np.minimum(np.minimum(a,b),c), np.maximum(np.maximum(a,b),c))


class _Static:
    """Conservative summed-volume grid; reject only provably disjoint AABBs."""
    def __init__(self, v, t, step):
        self.lo, self.hi = v.min(axis=0), v.max(axis=0)
        self.tree = BVHTree.FromPolygons(v.tolist(),t.tolist(),all_triangles=True)
        self.step = step
        self.shape = ((self.hi-self.lo)/step).astype(np.int32)+2
        low, high = _bounds(v,t)
        low = self._bin(low)
        high = self._bin(high)+1
        # Paint each complete triangle bounding box via 3D difference arrays.
        grid = np.zeros(self.shape, dtype=np.int32)
        for i in range(8):
            xyz = tuple((high if (i>>a)&1 else low)[:,a] for a in range(3))
            np.add.at(grid, xyz, (-1)**i.bit_count())
        for axis in range(3):
            grid.cumsum(axis=axis, out=grid)
        np.greater(grid,0,out=grid,casting='unsafe')
        grid = np.pad(grid, ((1,0),)*3)
        for axis in range(3):
            grid.cumsum(axis=axis, out=grid)
        self.grid = grid

    def _bin(self,points):
        return np.clip(((points-self.lo)/self.step).astype(np.int32),0,self.shape-2)

    def pairs(self,v,t,low,high):
        use = ((high>=self.lo)&(low<=self.hi)).all(axis=1)
        if not use.any():
            return []
        a,b = self._bin(low[use]), self._bin(high[use])+1
        count = np.zeros(len(a),dtype=np.int32)
        for i in range(8):
            xyz = tuple((a if (i>>axis)&1 else b)[:,axis] for axis in range(3))
            count += self.grid[xyz] * (-1)**i.bit_count()
        if not count.any():
            return []
        test = np.flatnonzero(use)[count>0]
        indices,back = np.unique(t[test],return_inverse=True)
        bv = BVHTree.FromPolygons(v[indices].tolist(),back.reshape(-1,3).tolist(),all_triangles=True)
        return [(int(test[i]),j) for i,j in bv.overlap(self.tree)]


class Checker:
    """Cache both static BVHs for a sequence. last contains the last index pairs."""
    def __init__(self,pickup=P01,mirror=H00000):
        self.pickup = _Static(*get_body(),.036)
        self.station = _Static(*get_station_body(pickup,mirror),.05)
        self.last = {}

    @staticmethod
    def get_body():
        return get_body()

    def check(self,verts,triangles):
        v=np.asarray(verts,dtype=np.float32).reshape(-1,3)
        t=np.asarray(triangles,dtype=np.int32).reshape(-1,3)
        if not np.isfinite(v).all() or (len(t) and (t.min()<0 or t.max()>=len(v))):
            raise ValueError("Moving arm mesh is invalid")
        self.last = {"pickup":[],"station":[]}
        if len(t):
            low,high=_bounds(v,t)
            for name in self.last:
                self.last[name]=getattr(self,name).pairs(v,t,low,high)
        return {k:len(vv) for k,vv in self.last.items()}

