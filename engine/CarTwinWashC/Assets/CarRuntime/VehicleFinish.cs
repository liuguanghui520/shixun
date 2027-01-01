using UnityEngine;
using UnityEngine.Rendering;

namespace CarTwin.Runtime
{
    // Shared by the current procedural car and future prefab material slots.
    internal static class VehicleFinish
    {
        const string Path="VehicleMaterials/";

        // The inspector assets own all appearance settings. Only non-mutating slots
        // are shared. No runtime code writes to the source .mat file.
        public static Material Shared(string name)
        {
            var source=Resources.Load<Material>(Path+name);
            if(!source || !source.shader || !source.shader.isSupported)
                throw new System.InvalidOperationException("Missing or unsupported material: "+Path+name);
            return source;
        }

        public static Material Instance(string name) => new Material(Shared(name)){name=name};

        public static void ApplyPreset(Material target,string name)
        {
            var source=Shared(name);
            if(target.shader!=source.shader)
                throw new System.InvalidOperationException("Vehicle material slot requires "+source.shader.name);
            target.CopyPropertiesFromMaterial(source);
            target.name=name;
        }

        public static Material Paint() => Instance("Paint_OceanBlue");
        public static Material Alloy() => Instance("Metal_SatinAlloy");
        public static Material Glass() => Instance("Glass_Laminated");

        public static void Tint(Material target,string id) =>
            ApplyPreset(target,id=="CAR_002"?"Paint_Crimson":id=="CAR_003"?"Paint_Silver":"Paint_OceanBlue");

        public static void SetLights(Material front,Material rear,Telemetry state)
        {
            if(front) ApplyPreset(front,state.headlight?"Light_Head_On":"Light_Head_Off");
            if(rear) ApplyPreset(rear,state.headlight?"Light_Tail_On":state.engine?"Light_Tail_Running":"Light_Tail_Off");
        }

        // The single-pass asset can be dragged directly onto imported geometry.
        // The procedural car also separates filtering and highlights for crossed panes.
        public static Material Glass(string preset,out Material filter)
        {
            var reflection=Instance(preset);
            filter=new Material(reflection);
            ConfigureGlass(filter,preset+" transmission",1,BlendMode.DstColor,BlendMode.Zero,3010);
            ConfigureGlass(reflection,preset+" reflection",2,BlendMode.One,BlendMode.One,3011);
            return reflection;
        }

        static void ConfigureGlass(Material m,string label,int layer,BlendMode src,BlendMode dst,int queue)
        {
            m.name=label;
            m.SetFloat("_GlassLayer",layer);
            m.SetInt("_SrcBlend",(int)src);
            m.SetInt("_DstBlend",(int)dst);
            m.renderQueue=queue;
        }

    }
}
