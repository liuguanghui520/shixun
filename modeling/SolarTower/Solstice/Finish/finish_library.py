"""Independent Solstice materials. No side effects when imported.
Plain Python writes a MaterialX library. In Blender, call create() explicitly.
Input coordinates are metres, with the UV U axis following the draw direction.
"""
import json
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parent
FINISH={'Powder':.40,'Pearl':.58,'Glazing':.25}

def settings():
    return json.loads((ROOT/'Library.json').read_text('utf8'))['layers']

def texture(record,kind):
    stem=record['name']
    return 'Textures/'+stem+'/'+stem+'_'+kind+'.png'

def materialx():
    doc=ET.Element('materialx',version='1.38')
    def connect(parent,key,typ,src=None,value=None):
        arg=ET.SubElement(parent,'input',name=key,type=typ)
        if src is not None:arg.set('nodename',src.attrib['name'])
        if value is not None:arg.set('value',str(value))
    for rec in settings():
        name=rec['name']
        def add(tag,suffix,t='float'):
            return ET.SubElement(doc,tag,name='S34_'+name+'_'+suffix,type=t)
        st=add('texcoord','UVmetres','vector2')
        connect(st,'index','integer',value=0)
        scale=add('multiply','UV','vector2')
        connect(scale,'in1','vector2',st)
        connect(scale,'in2','float',value=1/rec['repeat_m'])
        def image(k,typ):
            q=add('image',k,typ)
            if k=='BaseColor':q.set('colorspace','srgb_texture')
            connect(q,'file','filename',value=texture(rec,k))
            connect(q,'texcoord','vector2',scale)
            connect(q,'uaddressmode','string',value='periodic')
            connect(q,'vaddressmode','string',value='periodic')
            return q
        base=image('BaseColor','color3')
        nrm=image('Normal','vector3')
        packed=image('ORM','vector3')
        tangent=add('normalmap','Bump','vector3')
        connect(tangent,'in','vector3',nrm)
        channels=[]
        for i,k in enumerate(['Cavity','Roughness','Metalness']):
            q=add('extract',k)
            connect(q,'in','vector3',packed)
            connect(q,'index','integer',value=i)
            channels.append(q)
        bs=add('standard_surface','Surface','surfaceshader')
        connect(bs,'base','float',channels[0])
        connect(bs,'base_color','color3',base)
        connect(bs,'specular_roughness','float',channels[1])
        connect(bs,'metalness','float',channels[2])
        connect(bs,'normal','vector3',tangent)
        connect(bs,'coat','float',value=FINISH.get(name,0.))
        connect(bs,'coat_roughness','float',value=.208)
        out=add('surfacematerial','Material','material')
        connect(out,'surfaceshader','surfaceshader',bs)
    ET.indent(doc,space='  ')
    ET.ElementTree(doc).write(ROOT/'Solstice.mtlx',encoding='utf-8',xml_declaration=True)

def create(uv_m=1.):
    """Blender 4.3+. Use uv_m=.25 for source arm meshes, 1.0 for Works."""
    import bpy
    if uv_m<=0:raise ValueError('uv_m must be positive')
    made={}
    def rgb(hexstr):
        f=lambda x:x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
        return tuple(f(x/255) for x in bytes.fromhex(hexstr))+(1.,)
    for rec in settings():
        key=rec['name']
        label='S34_'+key+'_'+('%g'%uv_m)+'m'
        old=bpy.data.materials.get(label)
        if old and old.get('SFT1')==key:
            made[key]=old
            continue
        mat=bpy.data.materials.new(label)
        made[key]=mat
        mat['SFT1']=key
        mat['repeat_m']=rec['repeat_m']
        mat.use_nodes=True;mat.use_fake_user=True;mat.asset_mark()
        mat.diffuse_color=rgb(rec['srgb'])
        mat.roughness=rec['rough'];mat.metallic=rec['metal']
        nodes=mat.node_tree.nodes
        link=mat.node_tree.links.new
        surf=nodes.get('Principled BSDF')
        surf.location=(455,175)
        surf.inputs['Coat Weight'].default_value=FINISH.get(key,0.)
        surf.inputs['Coat Roughness'].default_value=.208
        nodes.get('Material Output').location=(815,175)
        def add(typ,x,y,tag):
            q=nodes.new(typ);q.location=(x,y);q.label=tag;return q
        tex=add('ShaderNodeTexCoord',-1190,75,'UV')
        scl=add('ShaderNodeVectorMath',-944,75,'Physical repeat')
        scl.operation='SCALE'
        scl.inputs['Scale'].default_value=uv_m/rec['repeat_m']
        link(tex.outputs['UV'],scl.inputs[0])
        def sample(k,y):
            q=add('ShaderNodeTexImage',-655,y,key+' / '+k)
            q.image=bpy.data.images.load(str(ROOT/texture(rec,k)),check_existing=True)
            q.image.colorspace_settings.name='sRGB' if k=='BaseColor' else 'Non-Color'
            q.extension='REPEAT'
            link(scl.outputs[0],q.inputs['Vector'])
            return q.outputs['Color']
        base=sample('BaseColor',510)
        norm=sample('Normal',-256)
        orm=sample('ORM',85)
        c=add('ShaderNodeSeparateColor',-290,80,'Cavity / roughness / metal')
        link(orm,c.inputs[0])
        albedo=add('ShaderNodeMixRGB',50,440,'Microcavity')
        albedo.blend_type='MULTIPLY';albedo.inputs[0].default_value=1.
        link(base,albedo.inputs[1]);link(c.outputs[0],albedo.inputs[2])
        link(albedo.outputs[0],surf.inputs['Base Color'])
        link(c.outputs[1],surf.inputs['Roughness']);link(c.outputs[2],surf.inputs['Metallic'])
        bump=add('ShaderNodeNormalMap',20,-216,'OpenGL +Y')
        bump.space='TANGENT'
        link(norm,bump.inputs['Color']);link(bump.outputs[0],surf.inputs['Normal'])
    return made

if __name__=='__main__':materialx()
