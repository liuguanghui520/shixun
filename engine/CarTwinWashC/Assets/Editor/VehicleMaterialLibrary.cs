using System;
using System.IO;
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

// Initial values are only for absent assets. Presets already in the project are
// authoritative, including after a rebuild, a palette change or a URP upgrade.
public static class VehicleMaterialLibrary
{
    const string Folder="Assets/Resources/VehicleMaterials";
    const string Finish="CarTwin/Automotive", Glass="CarTwin/AutoGlass", Lit="Universal Render Pipeline/Lit";

    static Color Rgb(int c) => new Color32((byte)(c>>16),(byte)(c>>8),(byte)c,255);
    [MenuItem("Car/Materials/Select library")]
    static void Locate()
    {
        Ensure();
        Selection.activeObject=AssetDatabase.LoadAssetAtPath<DefaultAsset>(Folder);
        EditorGUIUtility.PingObject(Selection.activeObject);
    }

    [MenuItem("Car/Materials/Create missing presets")]
    public static void Ensure()
    {
        if (!AssetDatabase.IsValidFolder("Assets/Resources")) AssetDatabase.CreateFolder("Assets","Resources");
        if (!AssetDatabase.IsValidFolder(Folder)) AssetDatabase.CreateFolder("Assets/Resources","VehicleMaterials");
        var items=new List<string>();
        void Keep(string id,string shaderName,Action<Material> init)
        {
            string path=Folder+"/"+id+".mat";
            var mat=AssetDatabase.LoadAssetAtPath<Material>(path);
            if (!mat)
            {
                if(File.Exists(path)) throw new InvalidOperationException("Invalid asset at "+path);
                var shader=Shader.Find(shaderName);
                if (!shader) throw new InvalidOperationException("Missing shader "+shaderName);
                mat=new Material(shader){ name=id };
                init(mat);
                AssetDatabase.CreateAsset(mat,path);
            }
            if(!mat.shader || mat.shader.name!=shaderName)
                throw new InvalidOperationException(path+" requires "+shaderName+". Preserve edits by moving the custom material first.");
            items.Add(path);
        }
        void Enamel(string id,int colour,float metal,float smooth,float coat,float top,float flakes,float strength)
        {
            Keep(id,Finish,m=>{
                m.SetColor("_BaseColor",Rgb(colour));
                m.SetFloat("_Metallic",metal); m.SetFloat("_Smoothness",smooth);
                m.SetFloat("_Coat",coat); m.SetFloat("_CoatSmoothness",top);
                m.SetFloat("_Flakes",flakes); m.SetFloat("_Reflectance",strength);
            });
        }
        void Glazing(string id,float r,float g,float b,float rough,float strength)
        {
            Keep(id,Glass,m=>{
                m.SetVector("_Transmission",new Vector4(r,g,b,1));
                m.SetFloat("_Roughness",rough); m.SetFloat("_Reflection",strength);
                m.renderQueue=3011;
            });
        }
        void Surface(string id,int colour,float metal,float smooth,Color? light=null)
        {
            Keep(id,Lit,m=>{
                m.SetColor("_BaseColor",Rgb(colour));
                m.SetFloat("_Metallic",metal); m.SetFloat("_Smoothness",smooth);
                if(!light.HasValue) return;
                m.EnableKeyword("_EMISSION");
                m.globalIlluminationFlags=MaterialGlobalIlluminationFlags.None;
                m.SetColor("_EmissionColor",light.Value);
            });
        }
        Enamel("Paint_OceanBlue",0x1659bd,.57f,.70f,1,.94f,.34f,1.24f);
        Enamel("Paint_Crimson",0xb71128,.57f,.70f,1,.94f,.34f,1.24f);
        Enamel("Paint_Silver",0xb9c3ce,.80f,.70f,1,.94f,.34f,1.24f);
        Enamel("Metal_SatinAlloy",0xc2cfdd,.89f,.76f,.09f,.82f,0,.92f);
        Glazing("Glass_Laminated",.62f,.77f,.80f,.066f,1f);
        Glazing("Glass_Side",.49f,.65f,.72f,.078f,1.07f);
        Glazing("Glass_Panorama",.27f,.39f,.47f,.084f,1.2f);
        Surface("Trim_Graphite",0x121921,.15f,.46f);
        Surface("Trim_Obsidian",0x101821,.34f,.86f);
        Surface("Rubber_Tyre",0x1b1f25,0,.24f);
        Surface("Brake_Caliper",0xef5127,.2f,.5f);
        Surface("Leather_Seat",0x394758,.08f,.35f);
        Surface("Leather_Saddle",0xb7825f,0,.32f);
        Surface("Leather_Piping",0xe1b38a,0,.26f);
        Surface("Display_On",0x255768,.12f,.50f,new Color(.045f,.62f,.78f));
        Surface("Display_Off",0x255768,.12f,.50f);
        Surface("Light_Head_On",0xe1f6ff,.28f,.81f,new Color(3.1f,5.2f,7.8f));
        Surface("Light_Head_Off",0x4b5969,.28f,.81f);
        Surface("Light_Tail_On",0xa50618,.26f,.78f,Rgb(0xff1025)*3.8f);
        Surface("Light_Tail_Running",0xa50618,.26f,.78f,Rgb(0xff1025)*.49f);
        Surface("Light_Tail_Off",0xa50618,.26f,.78f,Rgb(0xff1025)*.075f);
        AssetDatabase.SaveAssets();
        Debug.Log("[Car] Validated "+items.Count+" reusable vehicle materials");
    }

    [MenuItem("Car/Materials/Export URP package")]
    public static void Export()
    {
        Ensure();
        var destination=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../build/releases"));
        Directory.CreateDirectory(destination);
        var path=Path.Combine(destination,"Car-VehicleMaterials-URP.unitypackage");
        string[] paths={Folder,"Assets/Shaders/AutoGlass.shader","Assets/Shaders/Automotive.shader"};
        AssetDatabase.ExportPackage(paths,path,ExportPackageOptions.Recurse);
        if (!File.Exists(path) || new FileInfo(path).Length<1000)
            throw new InvalidOperationException("Material package failed "+path);
        Debug.Log("[Car] Exported "+path);
    }
}
