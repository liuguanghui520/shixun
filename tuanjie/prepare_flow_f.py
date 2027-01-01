"""Stage Flow F for the dashboard from the repository's Flow F delivery."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile


HOST = Path(__file__).resolve().parent
ROOT = HOST.parent
RELEASE = ROOT / 'build' / 'wash-c' / '7b8c009b30eb2be8'
WORK = ROOT / '.cache' / 'flow-f'
PROJECT = WORK / 'engine' / 'CarTwinWashC'
OUTPUT = HOST / 'flow-f'
FILES = ('webgpu.data', 'webgpu.framework.js', 'webgpu.loader.js', 'webgpu.wasm')
EDITOR = Path('D:/tuanjie/2022.3.62t20/Editor/Tuanjie.exe')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def install(files, *, replace=False):
    if OUTPUT.exists() and not replace:
        raise SystemExit(f'已有 Flow F 构建：{OUTPUT}')
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        staged = Path(tmp) / OUTPUT.name
        staged.mkdir()
        for name in FILES:
            source = files / name
            if not source.stat().st_size:
                raise ValueError(f'构建文件为空：{source}')
            shutil.copyfile(source, staged / name)
        previous = Path(tmp) / 'previous'
        if OUTPUT.exists():
            OUTPUT.rename(previous)
        try:
            staged.rename(OUTPUT)
        except OSError:
            if previous.exists():
                previous.rename(OUTPUT)
            raise
    print(f'大屏加载目录：{OUTPUT}', flush=True)


def preview():
    if OUTPUT.exists():
        print(f'使用当前 Flow F 构建：{OUTPUT}', flush=True)
        return
    manifest = json.loads((RELEASE / 'manifest.json').read_text(encoding='utf-8'))
    build = RELEASE / 'Build'
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        staged = Path(tmp)
        for name in FILES:
            source = build / name
            if name == 'webgpu.data' and not source.is_file():
                restore = runpy.run_path(str(ROOT / 'Handoff' / 'restore.py'))
                record = next(item for item, dest, _ in restore['inventory']() if dest == source)
                with (staged / name).open('wb') as stream:
                    restore['stitch'](record, stream)
            else:
                shutil.copyfile(source, staged / name)
            if digest(staged / name) != manifest['sha256'][f'Build/{name}']:
                raise ValueError(f'Flow F 文件摘要不符：{name}')
        install(staged)


def patch_source(path, replacements):
    original = path.read_text(encoding='utf-8-sig')
    code = original
    for before, after in replacements:
        if code.count(after) == 1:
            continue
        anchors = (before,) if isinstance(before, str) else before
        matches = [anchor for anchor in anchors if code.count(anchor) == 1]
        if len(matches) != 1:
            raise ValueError(f'{path.name} 缺少构建接入点：{before}')
        code = code.replace(matches[0], after)
    if code != original:
        path.write_text(code, encoding='utf-8')


def bind_facility_ids(layout, items):
    anchors = {}
    for group in layout['pieces']:
        for point in group['points']:
            point.pop('dashboardId', None)
            key = group['name'], point['x'], point['z']
            if key in anchors:
                raise ValueError(f'厂区模型坐标重复：{key}')
            anchors[key] = point
    for item in items:
        if item['kind'] != 'facility':
            continue
        point = anchors.get((item['asset'], item['x'], item['y']))
        if point is None or 'dashboardId' in point:
            raise ValueError(f"厂区设备无唯一模型坐标：{item['id']}")
        point['dashboardId'] = item['id']


def fleet_mesh(read_glb, source):
    doc, _, accessor = read_glb(source.read_bytes())
    packed = bytearray()
    triangles = []
    lower = [float('inf')] * 3
    upper = [float('-inf')] * 3
    vertex = struct.Struct('<6f4B2f4B')

    def transform(chain, point, translate):
        x, y, z = point
        for node in chain:
            if 'rotation' in node:
                qx, qy, qz, qw = node['rotation']
                tx, ty, tz = 2*(qy*z-qz*y), 2*(qz*x-qx*z), 2*(qx*y-qy*x)
                x, y, z = (x+qw*tx+qy*tz-qz*ty, y+qw*ty+qz*tx-qx*tz, z+qw*tz+qx*ty-qy*tx)
            if translate and 'translation' in node:
                tx, ty, tz = node['translation']
                x, y, z = x+tx, y+ty, z+tz
        return x, y, -z

    def visit(index, parents):
        node = doc['nodes'][index]
        if 'matrix' in node or 'skin' in node or node.get('scale', [1, 1, 1]) != [1, 1, 1]:
            raise ValueError(f"车队低模含非刚体节点：{source.name} / {node['name']}")
        chain = (node,) + parents
        if 'mesh' in node:
            for part in doc['meshes'][node['mesh']]['primitives']:
                attrs = part['attributes']
                positions = accessor(attrs['POSITION'], 'VEC3')
                normals = accessor(attrs['NORMAL'], 'VEC3')
                ids = [i for i, in accessor(part['indices'], 'SCALAR')]
                if part.get('mode', 4) != 4 or len(ids) % 3 or max(ids) >= len(positions) or len(positions) != len(normals):
                    raise ValueError(f'车队低模索引或顶点异常：{source.name}')
                color = doc['materials'][part['material']].get('pbrMetallicRoughness', {}).get('baseColorFactor', [1, 1, 1, 1])
                rgb = [round(max(0, min(1, c)) * 255) for c in color[:3]]
                first = len(packed) // vertex.size
                for pos, normal in zip(positions, normals):
                    point = transform(chain, pos, True)
                    for axis, value in enumerate(point):
                        lower[axis] = min(lower[axis], value)
                        upper[axis] = max(upper[axis], value)
                    packed.extend(vertex.pack(*point, *transform(chain, normal, False), *rgb, 255, 0., 0., 0, 0, 0, 0))
                for a, b, c in zip(ids[::3], ids[1::3], ids[2::3]):
                    # Reflect GLB coordinates into Unity, then reverse each face.
                    triangles.extend((first+a, first+c, first+b))
        for child in node.get('children', []):
            visit(child, chain)

    for root in doc['scenes'][doc.get('scene', 0)]['nodes']:
        visit(root, ())
    return (struct.pack('<III6f', 0x33415650, len(packed) // vertex.size, len(triangles), *lower, *upper)
            + packed + struct.pack(f'<{len(triangles)}I', *triangles))


def distant_fleet_mesh(model):
    header = struct.Struct('<III6f')
    vertex = struct.Struct('<6f4B2f4B')
    signature, count, _, *bounds = header.unpack_from(model)
    start = header.size
    end = start + count * vertex.size
    lower, upper = bounds[:3], bounds[3:]
    resolution = [8 / (hi - lo) for lo, hi in zip(lower, upper)]
    cells, clusters, remap = {}, [], []

    for point in vertex.iter_unpack(model[start:end]):
        key = tuple(round((value - lo) * scale) for value, lo, scale in zip(point[:3], lower, resolution))
        index = cells.get(key)
        if index is None:
            index = cells[key] = len(clusters)
            clusters.append([0.] * 10)
        cluster = clusters[index]
        for channel in range(9):
            cluster[channel] += point[channel]
        cluster[9] += 1
        remap.append(index)

    triangles, seen = [], set()
    for indices in struct.iter_unpack('<III', model[end:]):
        a, b, c = (remap[i] for i in indices)
        if a == b or b == c or c == a:
            continue
        key = tuple(sorted((a, b, c)))
        if key not in seen:
            seen.add(key)
            triangles.extend((a, b, c))

    packed = bytearray()
    points = [tuple(value / cluster[9] for value in cluster[:3]) for cluster in clusters]
    spans = [(min(axis), max(axis)) for axis in zip(*points)]
    for cluster, point in zip(clusters, points):
        # Keep the same physical footprint when switching between the two meshes.
        position = [(value - lo) / (hi - lo) * (full_hi - full_lo) + full_lo
                    for value, (lo, hi), full_lo, full_hi in zip(point, spans, lower, upper)]
        length = math.hypot(*cluster[3:6])
        normal = tuple(value / length for value in cluster[3:6]) if length else (0., 1., 0.)
        rgb = [round(value / cluster[9]) for value in cluster[6:9]]
        packed.extend(vertex.pack(*position, *normal, *rgb, 255, 0., 0., 0, 0, 0, 0))
    return (header.pack(signature, len(clusters), len(triangles), *bounds)
            + packed + struct.pack(f'<{len(triangles)}I', *triangles))


def prepare_project():
    if not PROJECT.exists():
        PROJECT.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=PROJECT.parent) as tmp:
            staged = Path(tmp) / PROJECT.name
            shutil.copytree(ROOT / 'engine' / PROJECT.name, staged)
            staged.rename(PROJECT)

    assets = PROJECT / 'Assets'
    runtime = assets / 'CarRuntime'
    plugins = assets / 'Plugins' / 'WebGL'
    layout_path = assets / 'Resources' / 'Works' / 'Layout.json'
    layout = json.loads(layout_path.read_text(encoding='utf-8'))
    site = (ROOT / 'scene' / 'site-data.js').read_text(encoding='utf-8').strip()
    bind_facility_ids(layout, json.loads(site.removeprefix('window.CSP_SITE=').removesuffix(';'))['items'])
    layout_text = json.dumps(layout, indent=2) + '\n'
    if layout_text != layout_path.read_text(encoding='utf-8'):
        layout_path.write_text(layout_text, encoding='utf-8')
    fleet_assets = assets / 'Resources' / 'DashboardFleet'
    fleet_assets.mkdir(exist_ok=True)
    geometry = runpy.run_path(str(ROOT / 'tools' / 'pv_geometry.py'))
    for index, model in enumerate(('Cleaner10', 'Pickup02', 'Observer07'), 1):
        source = ROOT / 'modeling' / 'PVInspection' / model / 'model' / f'{model}_LOD2.glb'
        mesh = fleet_mesh(geometry['read_glb'], source)
        geometry['write'](fleet_assets / f'{index}.bytes', mesh)
        geometry['write'](fleet_assets / f'{index}-far.bytes', distant_fleet_mesh(mesh))
    shutil.copyfile(HOST / 'DashboardView.cs', runtime / 'DashboardView.cs')
    shutil.copyfile(HOST / 'DashboardArm.cs', runtime / 'DashboardArm.cs')
    shutil.copyfile(HOST / 'DashboardWash.cs', runtime / 'DashboardWash.cs')
    shutil.copyfile(HOST / 'DashboardMirrorView.cs', runtime / 'DashboardMirrorView.cs')
    shutil.copyfile(HOST / 'DashboardMirrorInteraction.cs', runtime / 'DashboardMirrorInteraction.cs')
    shutil.copyfile(HOST / 'DashboardFacility.cs', runtime / 'DashboardFacility.cs')
    shutil.copyfile(HOST / 'DashboardRoute.cs', runtime / 'DashboardRoute.cs')
    shutil.copyfile(HOST / 'DashboardFleet.cs', runtime / 'DashboardFleet.cs')
    shutil.copyfile(HOST / 'DashboardFleetWorld.cs', runtime / 'DashboardFleetWorld.cs')
    shutil.copyfile(HOST / 'DashboardRoute.shader', assets / 'Resources' / 'DashboardRoute.shader')
    shutil.copyfile(HOST / 'DashboardMirrorMarker.shader', assets / 'Resources' / 'DashboardMirrorMarker.shader')
    # A serialized instancing material keeps the runtime shader variants in the player.
    for name in ('DashboardFleetWorld.shader', 'DashboardFleetWorld.shader.meta', 'DashboardFleetWorld.mat'):
        shutil.copyfile(HOST / name, assets / 'Resources' / name)
    shutil.copyfile(HOST / 'DashboardView.jslib', plugins / 'DashboardView.jslib')
    plugin_meta = (plugins / 'WashC.jslib.meta').read_text(encoding='utf-8')
    (plugins / 'DashboardView.jslib.meta').write_text(
        plugin_meta.replace('2b488f269b494667859ef806cd944928', '07924db54eda48188d10a16ed9ab6975'),
        encoding='utf-8')

    patch_source(PROJECT / 'ProjectSettings' / 'ProjectSettings.asset', (
        ('  runInBackground: 0\n', '  runInBackground: 1\n'),
    ))
    patch_source(runtime / 'CarBridge.cs', (
        ('public bool field=false, tour=false, aerial=false, autumn=false, intro=false;',
         'public bool field=false, tour=false, aerial=false, autumn=false, intro=false, dashboardSurvey=false;'),
        ('bool swap=next.field && track!=null && track.Autumn!=next.autumn;',
         'bool swap=next.field && track!=null && (track.Autumn!=next.autumn ||\n'
         '                track.DashboardSurvey!=next.dashboardSurvey);'),
        ('track=new TestField(transform,vehicleRoot,view,studio.Contact,next.autumn);',
         'track=new TestField(transform,vehicleRoot,view,studio.Contact,next.autumn,next.dashboardSurvey);'),
        ('                track.Lighting(state.night);\n                picture.SetOutdoor',
         '                track.Lighting(state.night);\n'
         '                if(track.DashboardSurvey && Site != null && !fleetBodyMaterial) BuildDashboardFleetGeometry();\n'
         '                picture.SetOutdoor'),
        ('if(!FlowFCameraFrame() && !StationFrame())',
         'if(!DashboardFrame() && !FlowFCameraFrame() && !StationFrame())'),
        ('if(!DrivingD && !service && scene.field && currentShot==0 && !InRepair)',
         'if(!DashboardFollowing && !DrivingD && !service && scene.field && currentShot==0 && !InRepair)'),
        ('bool service=DriveWash(dt) || HoldWashD();',
         'bool service=DriveWash(dt) || HoldWashD();\n'
         '            bool dashboardService=DriveDashboardWash();\n'
         '            service|=dashboardService;'),
        ('vehicle.Animate(currentShot==0?displayed:hero,dt);',
         'float? travel = UpdateDashboardPose(out float turn);\n'
         '            vehicle.Animate(currentShot==0?displayed:hero,dt,travel,turn);'),
        ('Site.Arm.Draw(view.transform.position,InRepair,vehicle.SprungBody);',
         'if(!DrawDashboardRepair()) Site.Arm.Draw(view.transform.position,InRepair,vehicle.SprungBody);'),
        ('            WashFeedback(dt);',
         '            if(dashboardService) DashboardWashFeedback();\n'
         '            else WashFeedback(dt);'),
        (('                track.DrawNature(picture.Tier,!service && displayed.online && displayed.engine?displayed.speed:0,dt);\n'
          '            // Escort',
          '                track.DrawNature(picture.Tier,!service && displayed.online && displayed.engine?displayed.speed:0,dt);\n'
          '            if (DashboardMirrorInput) Site.DrawDashboardMirrorMarkers();\n            // Escort'),
         '                track.DrawNature(picture.Tier,!service && displayed.online && displayed.engine?displayed.speed:0,dt);\n'
         '            if (DashboardObjectInput) Site.DrawDashboardMirrorMarkers();\n            // Escort'),
        (('            picture?.Dispose();\n            track?.Dispose();',
          '            picture?.Dispose();\n            DisposeDashboardRoute();\n            track?.Dispose();'),
         '            picture?.Dispose();\n            DisposeDashboardRoute();\n            DisposeDashboardWorldFleet();\n            track?.Dispose();'),
        ('            AfterDriveDFrame();\n            if(Site!=null && state.vehicleId=="CAR_002"',
         '            AfterDriveDFrame();\n            DrawDashboardWorldFleet(dt);\n'
         '            if(Site!=null && vehicleRoot.gameObject.activeSelf && state.vehicleId=="CAR_002"'),
    ))
    patch_source(runtime / 'TestField.cs', (
        ('public TestField(Transform root,Transform vehicle,Camera view,Texture2D contact,bool autumn)',
         'public bool DashboardSurvey { get; }\n\n'
         '        public TestField(Transform root,Transform vehicle,Camera view,Texture2D contact,bool autumn,bool dashboardSurvey)'),
        ('camera=view;\n            car=vehicle;',
         'camera=view;\n            DashboardSurvey=dashboardSurvey;\n            car=vehicle;'),
        ('Park=new SolarPark(site,camera,pavement);',
         'Park=new SolarPark(site,camera,pavement,dashboardSurvey);'),
        ('            convoy.Select(id);', '            if(!DashboardSurvey)convoy.Select(id);'),
        ('convoy.Frame(Park.Mode,camera.transform.position,car.position+Vector3.up*h);',
         'convoy.Frame(Park.Mode,camera.transform.position,car.position+Vector3.up*h,Park.DashboardFleetView);'),
        ('                Park.Draw(tier,car,speed);',
         '''                if(DashboardSurvey)
                {
                    var p=car.position;
                    var f=car.forward;
                    bool visible=car.gameObject.activeSelf;
                    pavement.SetVector(Pose,visible?new Vector4(p.x,p.z,f.x,f.z):new Vector4(10000,10000,0,1));
                    if(!visible){pavement.SetFloat("_Beams",0);pavement.SetFloat("_TailGlow",0);}
                }
                Park.Draw(tier,car,speed);'''),
    ))
    patch_source(runtime / 'SaltConvoy.cs', (
        ('public void Frame(string mode, Vector3 eye, Vector3 focus)',
         'public void Frame(string mode, Vector3 eye, Vector3 focus, bool dashboardFleet)'),
        ('bool show = vehicle.Independent || mode != "repair" && mode != "work" && (mode != "normal" || !vehicle.Covers(eye, focus));',
         'bool show = !dashboardFleet && (vehicle.Independent || mode != "repair" && mode != "work" && (mode != "normal" || !vehicle.Covers(eye, focus)));'),
    ))
    patch_source(runtime / 'SolarPark.cs', (
        ('    internal bool DriveDStations;', '    internal bool DriveDStations;\n    internal bool DashboardFleetView;'),
        ('internal sealed class SolarPark {', 'internal sealed partial class SolarPark {'),
        ('Orient();Instances=Calls=0;', 'OrientWithDashboardWash();Instances=Calls=0;'),
        ('internal Vector3 MirrorCentre(int index) => centres[index];',
         'internal Vector3 MirrorCentre(int index) => centres[index];\n'
         '    internal Vector3 DashboardMirrorSurface(int index,float u,float v) =>\n'
         '        poses[index].MultiplyPoint3x4(Axle+new Vector3(u,.35f,v));'),
        ('    internal int MirrorCount => centres.Length;',
         '    internal int DashboardFocusMirror=-1;\n'
         '    internal int MirrorCount => centres.Length;\n'
         '    internal Vector3 DashboardMirrorNormal(int index) => poses[index].MultiplyVector(Vector3.up);'),
        ('            if(lower2>far2 && (special<ids[0] || special>ids[ids.Count-1])){',
         '            if(lower2>far2 && (special<ids[0] || special>ids[ids.Count-1]) &&\n'
         '                (DashboardFocusMirror<ids[0] || DashboardFocusMirror>ids[ids.Count-1])){'),
        ('                int l=2;\n                if(!far) {',
         '                int l=2;\n                if(i==DashboardFocusMirror) l=0;\n                else if(!far) {'),
        ('public SolarPark(Transform site,Camera camera,Material ground)',
         'public SolarPark(Transform site,Camera camera,Material ground,bool dashboardSurvey)'),
        ('var p=DriveDSite.Position(j,new Vector3(r.ReadSingle(),0,r.ReadSingle()));',
         'var surveyed=new Vector3(r.ReadSingle(),0,r.ReadSingle());\n'
         '                var p=dashboardSurvey?surveyed:DriveDSite.Position(j,surveyed);'),
        ('        routeGuide.Dispose();', '        DisposeDashboardMirrorMarkers();\n        routeGuide.Dispose();'),
        ('works=new ElectricalWorks();', 'works=new ElectricalWorks(dashboardSurvey);'),
        ('        works=new ElectricalWorks(dashboardSurvey);Arm=new ServiceRig(works.Surface);',
         '        works=new ElectricalWorks(dashboardSurvey);Arm=new ServiceRig(works.Surface);\n'
         '        if(dashboardSurvey) Arm.PrepareDashboardSupport();'),
        ('works.Draw(eye,planes,tier,Mode);', 'works.Draw(eye,planes,tier,Mode,DashboardFacilityId);'),
    ))
    patch_source(runtime / 'ElectricalWorks.cs', (
        ('internal sealed class ElectricalWorks {', 'internal sealed partial class ElectricalWorks {'),
        ('internal sealed class Batch {', 'internal sealed partial class Batch {'),
        ('public float x=0,z=0; }', 'public float x=0,z=0; public string dashboardId; }'),
        ('public ElectricalWorks(){', 'public ElectricalWorks(bool dashboardSurvey){'),
        ('new Batch(plans[i]);', 'new Batch(plans[i],dashboardSurvey);'),
        ('public Batch(Design design){', 'public Batch(Design design,bool dashboardSurvey){'),
        ('models[i]=Read(r,plan.name+" L"+i,sign,i);', 'models[i]=Read(r,plan.name+" L"+i,sign,i,dashboardSurvey && i==2);'),
        ('models[i]=pack.Read(plan.name+" L"+i);', 'models[i]=pack.Read(plan.name+" L"+i,dashboardSurvey && i==2);'),
        ('internal Mesh Read(string title){', 'internal Mesh Read(string title,bool readable=false){'),
        ('int lod=0){', 'int lod=0,bool readable=false){'),
        ('int n,int ic){\n            mesh.subMeshCount=1;', 'int n,int ic,bool readable){\n            mesh.subMeshCount=1;'),
        ('\n                    Finish(mesh,min,max,n,ic);', '\n                    Finish(mesh,min,max,n,ic,readable);'),
        ('\n                Finish(mesh,min,max,n,ic);', '\n                Finish(mesh,min,max,n,ic,readable);'),
        ('mesh.UploadMeshData(true);', 'mesh.UploadMeshData(!readable);'),
        ('string shot,bool instanced,ref int instances)', 'string shot,string focusId,bool instanced,ref int instances)'),
        ('bool featured=shot==plan.name && (i==0 || d<16);',
         'bool featured=(focusId!=null && focusId==plan.points[i].dashboardId) || shot==plan.name && (i==0 || d<16);'),
        ('public void Draw(Vector3 eye,Plane[] planes,int tier,string shot){',
         'public void Draw(Vector3 eye,Plane[] planes,int tier,string shot,string focusId){'),
        ('group.Draw(finish,eye,planes,tier,shot,instanced,ref instances);',
         'group.Draw(finish,eye,planes,tier,shot,focusId,instanced,ref instances);'),
    ))
    patch_source(runtime / 'ServiceRig.cs', (
        ('public void Pose(Transform body,float time){\n        float step',
         'void SampleArm(Matrix4x4 mount,float time){\n        float step'),
        ('m[0]=body.localToWorldMatrix*Matrix4x4.Translate(pos[0]);', 'm[0]=mount;'),
        ('m[7]=m[8]=m[6];\n        m[9]=m[11]=Matrix4x4.Translate(Socket);',
         'm[7]=m[8]=m[6];\n    }\n    public void Pose(Transform body,float time){\n'
         '        SampleArm(body.localToWorldMatrix*Matrix4x4.Translate(pos[0]),time);\n'
         '        m[9]=m[11]=Matrix4x4.Translate(Socket);'),
        ('DisposeRetainer();\n        foreach(var mesh in parts)',
         'DisposeRetainer();\n        if(dashboardRail)Object.Destroy(dashboardRail);\n        foreach(var mesh in parts)'),
    ))
    patch_source(runtime / 'PVVehicle.cs', (
        (('void RunningGear(float speed,float dt)',
          'void RunningGear(float speed,float dt,float? dashboardSteer)'),
         'void RunningGear(float speed,float dt,float? dashboardSteer,float? dashboardTurn)'),
        ('float request=Abs(ManualSteer)>.01f?ManualSteer:RouteSteer;',
         'float request=dashboardSteer ?? (Abs(ManualSteer)>.01f?ManualSteer:RouteSteer);'),
        ('public void Animate(Telemetry state,float delta)\n        {',
         'public void Animate(Telemetry state,float delta) => Animate(state,delta,null,0f);\n\n'
         '        internal void Animate(Telemetry state,float delta,float? travel,float turn)\n        {'),
        ('float speed=online && engine?Number(state.speed):0;\n            if(ride!=null)',
         'float speed=online && engine?Number(state.speed):0;\n'
         '            float? dashboardSteer = null;\n'
         '            if (travel.HasValue && dt > 0f)\n'
         '            {\n'
         '                float metres = travel.Value;\n'
         '                speed = metres * 3.6f / dt;\n'
         '                dashboardSteer = Abs(metres) > .005f\n'
         '                    ? Atan(wheelbase * turn * Deg2Rad / metres) * Rad2Deg\n'
         '                    : Abs(turn) > .01f ? Sign(turn) * steerLimit : 0f;\n'
         '            }\n'
         '            if(ride!=null)'),
        (('RunningGear(speed,dt);', 'RunningGear(speed,dt,dashboardSteer);'),
         'RunningGear(speed,dt,dashboardSteer,travel.HasValue ? (float?)turn : null);'),
        ('if(travel>.0001f && Abs(dyaw)>.000001f && Abs(ManualSteer)<=.01f)',
         'if(!dashboardTurn.HasValue && travel>.0001f && Abs(dyaw)>.000001f && Abs(ManualSteer)<=.01f)'),
        ('if(travel==0f) continue;\n                angles[i]=Repeat(angles[i]+travel*ratio*Rad2Deg/radius,360f);',
         'float wheelTravel=observer && dashboardTurn.HasValue\n'
         '                    ? travel+(i%2==0?1:-1)*halfTrack*dashboardTurn.Value*Deg2Rad : travel*ratio;\n'
         '                if(wheelTravel==0f) continue;\n'
         '                angles[i]=Repeat(angles[i]+wheelTravel*Rad2Deg/radius,360f);'),
        ('internal Vector3? FlowFAim;',
         'internal Vector3? FlowFAim,DashboardScanAim;\n        internal float DashboardScanWeight;'),
        ('if(ride!=null && (FlowFAim.HasValue || ride.Survey>0) && online && engine)',
         'if(DashboardScanAim.HasValue || (ride!=null && (FlowFAim.HasValue || ride.Survey>0) && online && engine))'),
        ('InverseLerp(.63f,.88f,ride.Survey)', 'InverseLerp(.63f,.88f,ride?.Survey ?? 0f)'),
        ('var aim=FlowFAim??Vector3.Lerp', 'var aim=DashboardScanAim??FlowFAim??Vector3.Lerp'),
        ('pan=DeltaAngle(0,MoveTowardsAngle(pan,target,dt*98f));',
         'pan=DashboardScanAim.HasValue ? LerpAngle(panGoal,target,DashboardScanWeight) :\n'
         '                        DeltaAngle(0,MoveTowardsAngle(pan,target,dt*98f));'),
        ('tilt=MoveTowards(tilt,nextTilt,dt*73f);',
         'tilt=DashboardScanAim.HasValue ? Lerp(tiltGoal,nextTilt,DashboardScanWeight) :\n'
         '                    MoveTowards(tilt,nextTilt,dt*73f);'),
    ))
    patch_source(runtime / 'WashCControl.cs', (
        ('        internal const float Left', '        internal const float TotalSeconds = 65.65f;\n'
         '        internal const float Left'),
        ('        internal void Tick(float dt)', '''        // The dashboard owns the clock. Seeking must reproduce the pose even after a hidden frame.
        internal void SampleDashboard(float progress)
        {
            time = progress * TotalSeconds;
            leg = 1;
            while (leg < Done && time >= Seconds[leg]) time -= Seconds[leg++];
            if (leg == Done || progress >= 1f)
            {
                leg = Done;Current = default;PhaseT = 1f;Spin = 0f;rpm = 0;
                return;
            }
            PhaseT = (float)(time / Seconds[leg]);
            Current = Sample(leg, time);
            SpinProfile();
        }
        internal void Tick(float dt)'''),
    ))
    patch_source(runtime / 'WashCEffects.cs', (
        ('        readonly WashCEffectsMask film', '''        static readonly int DashboardFace=Shader.PropertyToID("_DashboardWashFace");
        static readonly int DashboardRight=Shader.PropertyToID("_DashboardWashRight");
        static readonly int DashboardNormal=Shader.PropertyToID("_DashboardWashNormal");
        readonly WashCEffectsMask film'''),
        ('Vector3 rollerCenter,Vector3 rollerAxis,Transform roller=null,int tier=3)',
         'Vector3 rollerCenter,Vector3 rollerAxis,Transform roller=null,int tier=3,\n'
         '            Quaternion? dashboardBearing=null,Vector3 dashboardFace=default)'),
        ('            Vector3 p=rollerCenter-Face;', '''            var bearing=dashboardBearing ?? Quaternion.identity;
            var inverse=Quaternion.Inverse(bearing);
            Vector3 p=inverse*(rollerCenter-(dashboardBearing.HasValue ? dashboardFace : Face));
            rollerAxis=inverse*rollerAxis;
            Shader.SetGlobalVector(DashboardFace,dashboardBearing.HasValue
                ? new Vector4(dashboardFace.x,dashboardFace.y,dashboardFace.z,1) : Vector4.zero);
            if(dashboardBearing.HasValue)
            {
                Shader.SetGlobalVector(DashboardRight,bearing*Vector3.right);
                Shader.SetGlobalVector(DashboardNormal,bearing*Normal);
            }'''),
        ('pending|=film.Tick(dt,touching,paused,spray,u,v,a,b,d,z);',
         'if(!dashboardBearing.HasValue) pending|=film.Tick(dt,touching,paused,spray,u,v,a,b,d,z);'),
        ('            disposed=true;\n            Shader.SetGlobalVector(Plate,Vector4.zero);',
         '            disposed=true;\n            Shader.SetGlobalVector(DashboardFace,Vector4.zero);\n'
         '            Shader.SetGlobalVector(Plate,Vector4.zero);'),
    ))
    shaders = assets / 'Shaders'
    patch_source(shaders / 'WashCPile.shader', (
        ('    float4 _DriveENip;', '    float4 _DriveENip;\n'
         '    float4 _DashboardWashFace,_DashboardWashRight,_DashboardWashNormal;'),
        ('        const float3 planeN=float3(0.,.68,-.73321206);\n'
         '        const float3 upPlate=float3(0.,.73321206,.68);',
         '''        float3 planeN=lerp(float3(0.,.68,-.73321206),_DashboardWashNormal.xyz,_DashboardWashFace.w);
        float3 axis=lerp(float3(1.,0.,0.),_DashboardWashRight.xyz,_DashboardWashFace.w);
        float3 upPlate=cross(axis,planeN);
        float3 glass=lerp(DDWashFace,_DashboardWashFace.xyz,_DashboardWashFace.w);'''),
        ('dot(w-DDWashFace,planeN)', 'dot(w-glass,planeN)'),
        ('float2(w.x-DDWashFace.x,dot(w-DDWashFace,upPlate))', 'float2(dot(w-glass,axis),dot(w-glass,upPlate))'),
    ))
    patch_source(shaders / 'WashCSpray.shader', (
        ('        float4 _DriveENip;', '        float4 _DriveENip;\n'
         '        float4 _DashboardWashFace,_DashboardWashRight,_DashboardWashNormal;'),
        ('            const float3 normal=float3(0.,.68,-.73321206);\n'
         '            const float3 slope=float3(0.,.73321206,.68);',
         '''            float3 normal=lerp(float3(0.,.68,-.73321206),_DashboardWashNormal.xyz,_DashboardWashFace.w);
            float3 along=lerp(float3(1.,0.,0.),_DashboardWashRight.xyz,_DashboardWashFace.w);
            float3 slope=cross(along,normal);
            float3 glass=lerp(DDWashFace,_DashboardWashFace.xyz,_DashboardWashFace.w);'''),
        ('float axisX=TransformObjectToWorldDir(float3(0.,0.,1.)).x;',
         'float axisX=dot(TransformObjectToWorldDir(float3(0.,0.,1.)),along);'),
        ('+float3(.14*(r-.5),0.,0.);', '+along*(.14*(r-.5));'),
        ('w=DDWashFace+float3(source.x,0.,0.)', 'w=glass+along*source.x'),
        ('dot(w-DDWashFace,normal)', 'dot(w-glass,normal)'),
    ))
    print(f'大屏团结工程：{PROJECT}', flush=True)


def build(editor):
    if not editor.is_file():
        raise SystemExit(f'未找到团结编辑器：{editor}')
    if not (editor.parent / 'Data' / 'PlaybackEngines' / 'WebGLSupport').is_dir():
        raise SystemExit('请先为团结 1.11.3 安装 WebGL Build Support。')
    prepare_project()
    log = WORK / 'webgpu-build.log'
    export = WORK / 'build' / 'staging' / 'wash-c' / 'webgpu'
    (export / 'wash-c.id').unlink(missing_ok=True)
    print(f'构建日志：{log}', flush=True)
    result = subprocess.run([str(editor), '-batchmode', '-nographics', '-quit', '-projectPath', str(PROJECT),
                             '-buildTarget', 'WebGL', '-executeMethod', 'CarBuild.BuildPV', '-logFile', str(log)],
                            cwd=WORK, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if result.returncode or not (export / 'wash-c.id').is_file():
        raise SystemExit(f'WebGPU 构建失败（退出码 {result.returncode}）。查看 {log}')
    install(export / 'Build', replace=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('preview', 'project', 'build'))
    parser.add_argument('--editor', type=Path, default=EDITOR)
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    if args.action == 'preview':
        preview()
    elif args.action == 'project':
        prepare_project()
    else:
        build(args.editor.resolve())


if __name__ == '__main__':
    main()
