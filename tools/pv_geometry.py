"""Bake the Car PV fleet GLB into editor-only mesh streams for Tuanjie. No third-party dependencies."""
import hashlib
import io
import json
import math
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/"engine/CarTwinPV/Assets/PVInput"
KEYS = ["Pickup02","Cleaner10","Observer07"]
def require(condition, message):
    if not condition:
        raise ValueError(message)


def write(path, data):
    if not path.is_file() or path.read_bytes() != data:
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_bytes(data)
        temp.replace(path)


def read_glb(raw):
    magic, ver, size, end, tag = struct.unpack_from("<4sIII4s", raw)
    require((magic, ver, size, tag) == (b"glTF", 2, len(raw), b"JSON"), "Expected binary glTF 2")
    doc = json.loads(raw[20:20+end])
    count, tag = struct.unpack_from("<I4s", raw, end+20)
    require(tag == b"BIN\0" and end+28+count == size, "Invalid GLB payload")
    buf = memoryview(raw)[end+28:]

    def view(key):
        v = doc["bufferViews"][key]
        require(v["buffer"] == 0 and "byteStride" not in v, "Expected packed Blender accessors")
        start = v.get("byteOffset", 0)
        return buf[start:start+v["byteLength"]]

    def accessor(key, kind):
        a = doc["accessors"][key]
        require(a["type"] == kind and "sparse" not in a and not a.get("normalized"), "Invalid accessor")
        c = a["componentType"]
        fmt = "<" + ({5121: "B", 5123: "H", 5125: "I"}[c] if kind == "SCALAR" and c!=5126 else
                     {5126: {"SCALAR":"f","VEC2": "2f", "VEC3": "3f", "VEC4":"4f"}[kind]}[c])
        data = view(a["bufferView"])
        start = a.get("byteOffset", 0)
        stop = start + a["count"]*struct.calcsize(fmt)
        require(0 <= start < stop <= len(data), "Invalid range")
        return list(struct.iter_unpack(fmt, data[start:stop]))
    return doc, view, accessor


def convert(key):
    SOURCE=ROOT/"modeling/PVInspection"/key/"model"/(key+".glb")
    OUT=ROOT/"engine/CarTwinPV/Assets/PVInput"/key
    OUT.mkdir(parents=True, exist_ok=True)
    raw = SOURCE.read_bytes()
    doc, view, accessor = read_glb(raw)
    mats=doc["materials"]
    assert len({m['name'] for m in mats}) == len(mats)
    if key=="Cleaner10":motion(doc,accessor,OUT.parents[1]/'Resources'/'PV')
    stream = io.BytesIO()

    def put(fmt, *values):
        stream.write(struct.pack("<"+fmt,*values))

    def name(value):
        b = value.encode("utf-8")
        put("i", len(b))
        stream.write(b)

    nodes, meshes = doc["nodes"], doc["meshes"]
    roots = doc["scenes"][doc["scene"]]["nodes"]
    require(len(roots)==1 and len({n["name"] for n in nodes})==len(nodes), "Single named hierarchy required")
    put("4s2i", b"RSM1", len(nodes), len(meshes))
    parents = {}
    for i, node in enumerate(nodes):
        for child in node.get("children", []):
            require(child not in parents, "Multiple parents")
            parents[child] = i
    require(set(range(len(nodes)))-parents.keys()==set(roots), "Disconnected nodes")
    for i, node in enumerate(nodes):
        require("matrix" not in node and "skin" not in node, "Rigid TRS nodes only")
        name(node["name"])
        x,y,z = node.get("translation", [0,0,0])
        qx,qy,qz,qw = node.get("rotation",[0,0,0,1])
        put("ii10f",parents.get(i,-1),node.get("mesh",-1),x,y,-z,-qx,-qy,qz,qw,*node.get("scale",[1,1,1]))
    triangles = vertices = slots = 0
    vertex = struct.Struct("<8f")
    for mesh in meshes:
        name(mesh["name"])
        data = bytearray()
        groups = {}
        for part in mesh["primitives"]:
            require(part.get("mode",4)==4, "Only triangle lists supported")
            attrs = part["attributes"]
            pos = accessor(attrs["POSITION"],"VEC3")
            norm = accessor(attrs["NORMAL"],"VEC3")
            uv = accessor(attrs["TEXCOORD_0"],"VEC2")
            require(len(pos)==len(norm)==len(uv), "Unaligned vertex channels")
            first = len(data)//vertex.size
            for (x,y,z),(nx,ny,nz),(u,v) in zip(pos,norm,uv):
                data.extend(vertex.pack(x,y,-z,nx,ny,-nz,u,1-v))
            ids = [a for a, in accessor(part["indices"],"SCALAR")] if "indices" in part else range(len(pos))
            require(len(ids)%3==0 and max(ids)<len(pos), "Invalid triangle indices")
            indices = groups.setdefault(mats[part["material"]]["name"],[])
            for k in range(0,len(ids),3):
                indices.extend((first+ids[k],first+ids[k+2],first+ids[k+1]))
            triangles += len(ids)//3
        n = len(data)//vertex.size
        vertices += n
        slots += len(groups)
        put("ii", n,len(groups))
        stream.write(data)
        for label, ids in groups.items():
            name(label)
            put("i",len(ids))
            put(str(len(ids))+"I",*ids)
    report = dict(source=SOURCE.name, sha256=hashlib.sha256(raw).hexdigest(), nodes=len(nodes), meshes=len(meshes),
                  slots=slots, materials=len(mats), triangles=triangles, vertices=vertices)
    write(OUT / "Vehicle.bytes",stream.getvalue())
    write(OUT / "geometry.json", (json.dumps(report,indent=2)+"\n").encode())
    print(report)



def motion(doc,accessor,target):
    from bisect import bisect_right
    anim,=doc["animations"]
    paths=anim["channels"]
    frames=101
    dest=io.BytesIO()
    dest.write(struct.pack("<ii",len(paths),frames))
    for channel in paths:
        sampler=anim["samplers"][channel["sampler"]]
        destNode=channel["target"];name=doc["nodes"][destNode["node"]]["name"].encode()
        rotation=destNode["path"]=="rotation"
        assert (rotation or destNode["path"]=="translation") and len(name)<128
        assert sampler.get("interpolation","LINEAR")=="LINEAR"
        times=[t[0] for t in accessor(sampler["input"],"SCALAR")]
        values=accessor(sampler["output"],"VEC4" if rotation else "VEC3")
        assert len(times)==len(values)
        dest.write(bytes((len(name),))+name+bytes((int(rotation),)))
        for i in range(frames):
            t=4*i/(frames-1)
            j=max(0,min(len(times)-2,bisect_right(times,t)-1))
            a,b=values[j:j+2]
            k=max(0,min(1,(t-times[j])/(times[j+1]-times[j])))
            if rotation and sum(x*y for x,y in zip(a,b))<0:b=[-y for y in b]
            v=[x*(1-k)+y*k for x,y in zip(a,b)]
            if rotation:
                d=math.sqrt(sum(x*x for x in v))
                dest.write(struct.pack("<4f",-v[0]/d,-v[1]/d,v[2]/d,v[3]/d))
            else:dest.write(struct.pack("<3f",v[0],v[1],-v[2]))
    target.mkdir(exist_ok=True,parents=True)
    write(target/"WashMotion.bytes",dest.getvalue())
if __name__=="__main__":
    for key in KEYS:convert(key)
