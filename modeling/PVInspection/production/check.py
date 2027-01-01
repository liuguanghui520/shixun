"""Audit the delivered GLBs independently of Blender, using only Python 3.11.

    python -B modeling/PVInspection/production/check.py Pickup02

Inspect each model and its three reduced packages. Measurements use the
default node transforms, actual referenced vertices and the whole parent
chain. Report axes are the source Blender convention (right, forward, up).
This is a project check for rigid, indexed meshes from release.py. It
doesn't simulate moving mechanisms, evaluate skins, or certify real fit.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

BASE = Path(__file__).resolve().parents[1]
SUFFIXES = ('', '_LOD0', '_LOD1', '_LOD2')
# Axle positions and radii follow the source design, in mm. P02 is the
# ordinary dual cab WITH tub. The 5265 mm cab-chassis is a different variant.
SPECS = {
    'Pickup02': dict(y=(1667.5, -1417.5), track=(1535, 1550), r=388.15,
                     lwh=(5325, 1855, 1865), lod=(400000, 120000, 25000)),
    'Cleaner10': dict(y=(1960, -1940), track=(1820, 1820), r=589.75,
                      lwh=(6160, 2300, 2933), lod=(550000, 160000, 30000)),
    'Observer07': dict(y=(256, -256), track=(566, 566), r=168,
                       lwh=(990, 698, 1074), lod=(180000, 50000, 10000)),
}
FORMATS = {5120:'b', 5121:'B', 5122:'h', 5123:'H', 5125:'I', 5126:'f'}
SIZES = {'SCALAR':1, 'VEC2':2, 'VEC3':3, 'VEC4':4}
IDENTITY = (1.,0.,0.,0., 0.,1.,0.,0., 0.,0.,1.,0.)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def at(items, key, label):
    need(type(key) is int and 0 <= key < len(items), f'{label} index {key!r} out of range')
    return items[key]


def local(node):
    if 'matrix' in node:
        a = node['matrix']
        need(len(a) == 16 and all(map(math.isfinite,a)) and a[3::4] == [0,0,0,1],
             'invalid affine matrix')
        need(not any(k in node for k in ('translation','rotation','scale')), 'matrix and TRS both present')
        return tuple(a[j*4+i] for i in range(3) for j in range(4))
    u,v,w = node.get('translation', (0,0,0))
    a,b,c = node.get('scale', (1,1,1))
    x,y,z,t = node.get('rotation', (0,0,0,1))
    need(all(map(math.isfinite,(u,v,w,a,b,c))) and a*b*c != 0, 'invalid node transform')
    need(abs(x*x+y*y+z*z+t*t-1) < .0001, 'non-unit quaternion')
    return ((1-2*y*y-2*z*z)*a, 2*(x*y-z*t)*b, 2*(x*z+y*t)*c, u,
            2*(x*y+z*t)*a, (1-2*x*x-2*z*z)*b, 2*(y*z-x*t)*c, v,
            2*(x*z-y*t)*a, 2*(y*z+x*t)*b, (1-2*x*x-2*y*y)*c, w)


def compose(a,b):
    return tuple(a[i]*b[j]+a[i+1]*b[j+4]+a[i+2]*b[j+8]+(a[i+3] if j==3 else 0)
                 for i in (0,4,8) for j in range(4))


def hierarchy(g):
    nodes = g['nodes']
    roots = at(g['scenes'], g['scene'], 'scene')['nodes']
    result = {}
    def visit(k, parent, ancestors):
        node = at(nodes,k,'node')
        need(k not in result, f'node {k} cycles or has multiple parents')
        name = node['name']
        need(name and 'skin' not in node, 'expected a named rigid node')
        world = compose(parent,local(node))
        path = ancestors + (name,)
        result[k] = (path,world)
        for child in node.get('children',[]):
            visit(child,world,path)
    for root in roots:
        visit(root,IDENTITY,())
    need(len(result) == len(nodes), 'unreachable nodes')
    need(len({path[-1] for path,w in result.values()}) == len(result), 'duplicate node names')
    return result


class GLB:
    def __init__(self, file):
        raw = file.read_bytes()
        self.length = len(raw)
        self.digest = hashlib.sha256(raw).hexdigest()
        magic, version, total = struct.unpack_from('<4sII',raw)
        need((magic,version,total) == (b'glTF',2,len(raw)), 'invalid GLB header or length')
        n, tag = struct.unpack_from('<I4s',raw,12)
        need(tag == b'JSON' and n%4 == 0, 'invalid JSON chunk')
        self.g = g = json.loads(raw[20:20+n])
        need(g['asset']['version']=='2.0', 'expected glTF 2.0')
        size, tag = struct.unpack_from('<I4s',raw,n+20)
        need(tag == b'BIN\x00' and size%4==0 and n+28+size==total, 'invalid BIN chunk')
        buf, = g['buffers']
        need('uri' not in buf and 0 <= size-buf['byteLength'] <= 3, 'external or truncated buffer')
        data = memoryview(raw)[28+n:28+n+buf['byteLength']]
        self.views = []
        for v in g['bufferViews']:
            start, length = v.get('byteOffset',0), v['byteLength']
            need(v['buffer']==0 and 0<=start<start+length<=len(data), 'invalid bufferView range')
            self.views.append(data[start:start+length])
        self.arrays = []
        for i,ac in enumerate(g['accessors']):
            k, offset, count = ac['bufferView'], ac.get('byteOffset',0), ac['count']
            view = at(self.views,k,'bufferView')
            need('sparse' not in ac, 'unsupported sparse attributes')
            fmt = FORMATS[ac['componentType']]
            width = SIZES[ac['type']]
            unit = struct.calcsize('<'+fmt)
            width_bytes = unit*width
            bv = g['bufferViews'][k]
            stride = bv.get('byteStride',width_bytes)
            end = offset+(count-1)*stride+width_bytes
            need(count>0 and stride>=width_bytes and stride<=252 and stride%unit==0
                 and offset>=0 and (bv.get('byteOffset',0)+offset)%unit==0 and end<=len(view),
                 f'accessor {i} exceeds buffer or misaligned')
            self.arrays.append((view[offset:end],struct.Struct('<'+str(width)+fmt),stride,count))

    def rows(self,k):
        view,fmt,stride,count = at(self.arrays,k,'accessor')
        if stride==fmt.size:
            return fmt.iter_unpack(view)
        return (fmt.unpack_from(view,j*stride) for j in range(count))

    def accessor(self,k,kind,formats=(5126,)):
        ac = at(self.g['accessors'],k,'accessor')
        need(ac['type']==kind and ac['componentType'] in formats, f'unexpected format in accessor {k}')
        return ac['count']

    def materials(self):
        g = self.g
        images = []
        for im in g.get('images',[]):
            need('uri' not in im and im.get('mimeType')=='image/png', 'expected embedded PNG')
            data = at(self.views,im['bufferView'],'image bufferView')
            need(data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR'
                 and data[-8:-4] == b'IEND', 'invalid PNG structure')
            w,h = struct.unpack_from('>II',data,16)
            need(w>0 and h>0, 'zero-sized PNG')
            images.append(dict(name=im.get('name'), pixels=[w,h], bytes=len(data)))
        for tex in g.get('textures',[]):
            at(images,tex['source'],'texture source')
            if 'sampler' in tex:
                at(g.get('samplers',[]),tex['sampler'],'texture sampler')
        def walk(item):
            if isinstance(item,dict):
                for key,val in item.items():
                    if key.endswith('Texture'):
                        at(g.get('textures',[]),val['index'],'material texture')
                        need(not val.get('texCoord',0),'unsupported second texture coordinate set')
                    walk(val)
            elif isinstance(item,list):
                for el in item:
                    walk(el)
            elif isinstance(item,float):
                need(math.isfinite(item), 'non-finite material value')
        walk(g['materials'])
        names = [mat['name'] for mat in g['materials']]
        need(names and all(names) and len(set(names))==len(names), 'missing or duplicate material names')
        return names,images

    def meshes(self):
        g = self.g
        cache = set()
        meshes, materials = [],set()
        for mesh in g['meshes']:
            draw = []
            for p in mesh['primitives']:
                need(p.get('mode',4)==4 and 'targets' not in p, 'expected rigid triangles')
                at(g['materials'],p['material'],'primitive material')
                materials.add(p['material'])
                attrs = p['attributes']
                k = attrs['POSITION']
                n = self.accessor(k,'VEC3')
                for name,kind in [('NORMAL','VEC3'),('TEXCOORD_0','VEC2')]:
                    need(name in attrs,f'{mesh.get("name")} missing {name}')
                    need(self.accessor(attrs[name],kind)==n, 'inconsistent attribute count')
                for name,a in attrs.items():
                    need(at(g['accessors'],a,'attribute')['count']==n, 'attribute length mismatch')
                    if a not in cache:
                        need(all(all(map(math.isfinite,v)) for v in self.rows(a)),
                             f'non-finite {name} in accessor {a}')
                        cache.add(a)
                idx = p['indices']
                count = self.accessor(idx,'SCALAR',(5121,5123,5125))
                need(count%3==0, 'incomplete triangle')
                used = bytearray(n)
                for index, in self.rows(idx):
                    need(index<n, f'index out of bounds in accessor {idx}')
                    used[index]=1
                draw.append((k,used,count//3))
            need(draw, 'empty mesh')
            meshes.append(draw)
        return meshes,materials

    def animations(self):
        result = []
        g = self.g
        for clip in g.get('animations',[]):
            channels, active, times = set(),set(),[]
            for ch in clip['channels']:
                s = at(clip['samplers'],ch['sampler'],'animation sampler')
                t = ch['target']
                name = at(g['nodes'],t['node'],'animation target')['name']
                path = t['path']
                need(path in ('translation','rotation','scale'), 'unexpected animation path')
                need((name,path) not in channels,'duplicate animation target')
                channels.add((name,path))
                mode = s.get('interpolation','LINEAR')
                need(mode in ('STEP','LINEAR','CUBICSPLINE'), 'unknown interpolation')
                factor = 3 if mode=='CUBICSPLINE' else 1
                n = self.accessor(s['input'],'SCALAR')
                need(self.accessor(s['output'],'VEC4' if path=='rotation' else 'VEC3')==n*factor,
                     'inconsistent animation sample counts')
                keys = [t for t, in self.rows(s['input'])]
                need(keys[0]>=0 and all(map(math.isfinite,keys)) and
                     all(a<b for a,b in zip(keys,keys[1:])), 'invalid key times')
                times.extend((keys[0],keys[-1]))
                first = None
                for i,row in enumerate(self.rows(s['output'])):
                    need(all(map(math.isfinite,row)), 'non-finite animation data')
                    if i%factor!=factor//2:
                        continue
                    if path=='rotation':
                        need(abs(math.hypot(*row)-1)<.0002, 'non-unit animation quaternion')
                    if first is None:
                        first = row
                    distance = math.dist(first,row)
                    if path=='rotation':
                        distance = min(distance, math.dist(first,tuple(-a for a in row)))
                    if distance>1e-6:
                        active.add(name)
            need(channels and active and max(times)>min(times),'empty or static animation clip')
            result.append(dict(name=clip.get('name'),channels=len(channels),
                               duration_s=round(max(times)-min(times),6),moving_nodes=sorted(active)))
        return result


def mesh_bounds(glb,draw,m):
    # glTF Y-up, -Z forward. Invert the export axis conversion only after
    # resolving the complete hierarchy, including mirrored and tilted meshes.
    a,b,c,d, e,f,g,h, i,j,k,l = m
    lx=ly=lz=math.inf
    hx=hy=hz=-math.inf
    for accessor,used,_ in draw:
        for (x,y,z),valid in zip(glb.rows(accessor),used):
            if not valid:
                continue
            u,v,w = a*x+b*y+c*z+d, -(i*x+j*y+k*z+l), e*x+f*y+g*z+h
            if u<lx: lx=u
            if u>hx: hx=u
            if v<ly: ly=v
            if v>hy: hy=v
            if w<lz: lz=w
            if w>hz: hz=w
    return (lx*1000,ly*1000,lz*1000,hx*1000,hy*1000,hz*1000)


def envelope(boxes):
    boxes = list(boxes)
    need(boxes,'empty measured geometry')
    lo = [round(min(b[i] for b in boxes),4) for i in range(3)]
    hi = [round(max(b[i+3] for b in boxes),4) for i in range(3)]
    return dict(min_xyz_mm=lo,max_xyz_mm=hi,
                lwh_mm=[round(hi[i]-lo[i],4) for i in (1,0,2)])


def audit(file, key, level):
    source = GLB(file)
    g = source.g
    nodes = hierarchy(g)
    names,images = source.materials()
    meshes,used = source.meshes()
    clips = source.animations()
    spec = SPECS[key]
    warnings = []
    def compare(label,actual,target,tol):
        if abs(actual-target)>tol:
            warnings.append(f'{label} {actual:.3f} expected {target:.3f} ±{tol:g} mm')
    def pivot(name):
        m = transforms[name]
        return [round(x*1000,4) for x in (m[3],-m[11],m[7])]
    transforms = {p[-1]:m for p,m in nodes.values()}
    paths = {p[-1]:p for p,m in nodes.values()}
    need(key in paths and paths[key]==(key,), 'missing vehicle root')
    need(all(p[0]==key for p in paths.values()), 'object outside vehicle root')
    if key=='Cleaner10':
        need(clips,'missing cleaner animation')
        moving = clips[0]['moving_nodes']
        need('PV10_Brush_Roll' in moving and len(moving)>1, 'first clip must drive the brush and arm')
    boxes = {}
    triangles = vertices = primitives = 0
    for k,(path,m) in nodes.items():
        node = g['nodes'][k]
        if 'mesh' not in node:
            continue
        draw = at(meshes,node['mesh'],'node mesh')
        triangles += sum(r[2] for r in draw)
        vertices += sum(len(r[1]) for r in draw)
        primitives += len(draw)
        boxes[path] = mesh_bounds(source,draw,m)
    if level>=0 and triangles>spec['lod'][level]:
        warnings.append(f'LOD{level} {triangles} triangles exceeds {spec["lod"][level]}')
    wheels = {}
    for suffix in ('FL','FR','RL','RR'):
        name = 'Wheel_'+suffix
        parent = key if key=='Observer07' else 'Knuckle_'+suffix
        need(name in paths and paths[name][-2]==parent, f'{name} expected under {parent}')
        centre = pivot(name)
        ix = int(suffix[0]=='R')
        target = [spec['track'][ix]*(-.5 if suffix[1]=='L' else .5),spec['y'][ix],spec['r']]
        for axis,actual,wanted in zip('xyz',centre,target):
            compare(name+'.'+axis,actual,wanted,.05)
        geom = envelope(b for p,b in boxes.items() if name in p)
        floor = geom['min_xyz_mm'][2]
        compare(name+' contact',floor,0,(.8,1,3,8)[level+1])
        wheels[suffix] = dict(centre_xyz_mm=centre,reference_xyz_mm=target,ground_mm=floor,**geom)
    wheelbase = sum(wheels['F'+s]['centre_xyz_mm'][1]-wheels['R'+s]['centre_xyz_mm'][1]
                    for s in 'LR')/2
    track = [wheels[t+'R']['centre_xyz_mm'][0]-wheels[t+'L']['centre_xyz_mm'][0] for t in 'FR']
    anchors = ('CameraPan','CameraTilt') if key=='Observer07' else (
        'SteeringWheel','SpeedNeedle','Door_FL','Door_FR')
    if key=='Pickup02':
        anchors += ('Door_RL','Door_RR','Tailgate')
    for a in anchors:
        need(a in paths and any(a in p for p in boxes),f'missing or empty pivot {a}')
    if key=='Observer07':
        need('CameraPan' in paths['CameraTilt'], 'tilt is not a child of pan')
    info = dict(file=file.name,bytes=source.length,sha256=source.digest,
                nodes=len(nodes),meshes=len(meshes),mesh_instances=len(boxes),
                primitives=primitives,triangles=triangles,vertex_records=vertices,
                materials=len(names),used_materials=len(used),images=images,
                embedded=True,uv0_primitives=primitives,indices_checked=3*triangles,
                envelope=envelope(boxes.values()),wheels=wheels,
                wheelbase_mm=round(wheelbase,4),track_front_rear_mm=track,
                pivots_mm={a:pivot(a) for a in anchors},animations=clips,warnings=warnings)
    if level<0:
        info['material_names'] = names
        info['node_parents'] = {p[-1]:p[-2] if len(p)>1 else None for p in paths.values()}
        core = boxes.copy()
        if key=='Cleaner10':
            groups = {}
            for p,box in list(core.items()):
                if 'WashSystem' in p:
                    group = equipment(p) or 'other_wash_hardware'
                    groups.setdefault(group,[]).append(core.pop(p))
            info['with_mirrors_and_lightbar'] = envelope(core.values())
            info['wash_system'] = envelope(b for p,b in boxes.items() if 'WashSystem' in p)
            info['equipment_envelopes'] = {k:envelope(bs) for k,bs in groups.items()}
            if not {'front_water','rear_water','brush'} <= set(groups):
                warnings.append('Check attachment grouping for tanks and brush')
            core = {p:b for p,b in core.items() if 'mirror' not in p[-1].lower()
                    and not p[-1].startswith(('Beacon','Roof rail'))}
        elif key=='Pickup02':
            core = {p:b for p,b in core.items() if 'mirror' not in p[-1].lower()
                    and not p[-1].startswith('Repeater')}
            info['without_mirrors_including_handles'] = envelope(core.values())
            core = {p:b for p,b in core.items() if not p[-1].startswith(('Door handle','Handle trim'))}
        info['body_envelope'] = body = envelope(core.values())
        if key=='Cleaner10':
            info['body_basis'] = 'Carrier without WashSystem, mirrors, beacon towers and roof rails.'
        elif key=='Pickup02':
            info['body_basis'] = 'Dual cab with tub, excluding mirror assemblies and protruding door handles.'
        else:
            info['body_basis'] = 'Complete rover including antennae.'
        for label,val,ref in zip(('length','width','height'),body['lwh_mm'],spec['lwh']):
            compare(label,val,ref,3 if key=='Observer07' else 12)
    return info


def equipment(path):
    if 'PV10_Brush_Roll' in path:
        return 'brush'
    if 'PV10_Coupler_Release' in path:
        return 'spray_head'
    if 'PV10_Nose_650L' in path:
        return 'front_water'
    if 'PV10_Rear_Pair_800L' in path:
        return 'rear_water'
    return 'arm_and_auxiliary'


def report(asset):
    key = asset.name
    files = []
    issues = []
    for index,suffix in enumerate(SUFFIXES):
        file = asset/'model'/(key+suffix+'.glb')
        try:
            record = audit(file,key,index-1)
            print(file.name,record['triangles'],record['envelope']['lwh_mm'],record['warnings'],flush=True)
            files.append(record)
        except (OSError,ValueError,TypeError,KeyError,IndexError,struct.error,OverflowError) as e:
            issues.append(f'{file.name}: {type(e).__name__} {e}')
            print('ERROR',issues[-1],flush=True)
    if len(files)==4 and any(a['triangles']<b['triangles'] for a,b in zip(files,files[1:])):
        issues.append('LOD triangle counts increase with distance')
    result = dict(vehicle=key,coordinate='mm, +X right +Y forward +Z up, default GLB pose',
                  reference=SPECS[key],files=files,errors=issues,
                  status='error' if issues else 'warning' if any(f['warnings'] for f in files) else 'pass')
    dest = asset/'review'/'geometry.json'
    dest.parent.mkdir(exist_ok=True)
    tmp = dest.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n',encoding='utf-8')
    tmp.replace(dest)
    print(result['status'],dest)
    return int(bool(issues))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vehicle',choices=SPECS)
    raise SystemExit(report(BASE/parser.parse_args().vehicle))
