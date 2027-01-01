using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;

// Editor only. The prefabs reference independent, editable material assets.
public static class PVMaterials
{
    const string Output = "Assets/PVFinishes";
    const string Library = "Assets/Resources/VehicleMaterials/";
    const string Paint = "Paint_PearlWhite";

#pragma warning disable 0649 // Fields populated by JsonUtility from glTF 2.0.
    [Serializable] sealed class Source { public Finish[] materials; public Image[] images; public View[] bufferViews; public TextureRef[] textures; }
    [Serializable] sealed class Image { public int bufferView; public string mimeType; }
    [Serializable] sealed class TextureRef { public int source; }
    [Serializable] sealed class View { public int byteOffset, byteLength; }
    [Serializable] sealed class Map { public int index; }
    [Serializable] sealed class Finish
    {
        public string name, alphaMode;
        public bool doubleSided;
        public float[] emissiveFactor;
        public Pbr pbrMetallicRoughness;
        public Extensions extensions;
    }
    [Serializable] sealed class Pbr
    {
        public float[] baseColorFactor;
        public float metallicFactor, roughnessFactor;
        public Map metallicRoughnessTexture;
    }
    [Serializable] sealed class Extensions
    {
        public Clearcoat KHR_materials_clearcoat;
        public Emission KHR_materials_emissive_strength;
        public Sheen KHR_materials_sheen;
    }
    [Serializable] sealed class Clearcoat { public float clearcoatFactor, clearcoatRoughnessFactor; }
    [Serializable] sealed class Emission { public float emissiveStrength; }
    [Serializable] sealed class Sheen { public float sheenRoughnessFactor; }
#pragma warning restore 0649

    static Material Copy(string preset)
    {
        var source = AssetDatabase.LoadAssetAtPath<Material>(Library + preset + ".mat");
        if (!source || !source.shader) throw new InvalidDataException("Missing vehicle finish " + preset);
        return new Material(source);
    }

    static Vector2 AverageOrm(BinaryReader file, Source source, long start, int index)
    {
        var image = source.images[source.textures[index].source];
        var view = source.bufferViews[image.bufferView];
        if (image.mimeType != "image/png" || view.byteOffset < 0 || view.byteLength < 1 ||
            start + view.byteOffset + view.byteLength > file.BaseStream.Length)
            throw new InvalidDataException("Invalid embedded paint ORM");
        file.BaseStream.Position = start + view.byteOffset;
        var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false, true);
        try
        {
            if (!ImageConversion.LoadImage(texture, file.ReadBytes(view.byteLength), false))
                throw new InvalidDataException("Cannot decode paint ORM");
            var pixels = texture.GetPixels32();
            long metal = 0, rough = 0;
            foreach (var c in pixels) { metal += c.b; rough += c.g; }
            return new Vector2(metal, rough) / (255f * pixels.Length);
        }
        finally { UnityEngine.Object.DestroyImmediate(texture); }
    }

    static Material Make(Finish f, Vector2 orm)
    {
        var p = f.pbrMetallicRoughness;
        if (f.alphaMode == "BLEND")
        {
            if (f.name == "Glass_Laminated" || f.name == "Glass_Side") return Copy(f.name);
            var lens = Copy("Glass_Laminated");
            bool optical = f.name == "Observer_Lens_FrontGlass";
            lens.SetVector("_Transmission", optical ? new Vector4(.86f,.95f,.985f,1) : new Vector4(.86f,.92f,.97f,1));
            lens.SetFloat("_Reflection", optical ? .37f : .54f);
            lens.SetFloat("_Roughness", Mathf.Clamp(p.roughnessFactor * .7f, .03f, .12f));
            return lens;
        }
        bool paint = f.name == Paint;
        var coat = f.extensions?.KHR_materials_clearcoat;
        var sheen = f.extensions?.KHR_materials_sheen;
        var rgb = p.baseColorFactor;
        Color baseColor = new Color(rgb[0], rgb[1], rgb[2]);
        float metallic = paint ? orm.x : p.metallicFactor;
        float roughness = paint ? orm.y : p.roughnessFactor;
        bool illuminated = f.emissiveFactor != null && f.emissiveFactor.Length == 3;
        bool automotive = !illuminated && (paint || metallic >= .45f || (coat != null && coat.clearcoatFactor >= .14f)
            || f.name == "Trim_Satin" || f.name == "Rubber_Seals" || f.name == "Intake_Shadow");
        var m = automotive ? Copy("Paint_Crimson") : new Material(Shader.Find("Universal Render Pipeline/Lit"));
        // The automotive shader already evaluates clearcoat grain and specular AA
        // in object space. Feed it the authored linear ORM means, not an albedo map.
        if (paint) baseColor = Color.Lerp(Color.black, baseColor, .90f);
        else if (!illuminated && baseColor.maxColorComponent < .05f)
            baseColor = Color.Lerp(baseColor, new Color(.033f,.038f,.043f), .12f);
        if (sheen != null && sheen.sheenRoughnessFactor > 0)
            roughness = Mathf.Lerp(roughness, sheen.sheenRoughnessFactor, .17f);
        m.SetColor("_BaseColor", baseColor.gamma);
        m.SetFloat("_Metallic", metallic);
        m.SetFloat("_Smoothness", 1 - roughness);
        m.SetFloat("_Cull", f.doubleSided ? 0 : 2);
        if (automotive)
        {
            m.SetFloat("_Coat", paint ? 1 : coat?.clearcoatFactor ?? 0);
            m.SetFloat("_CoatSmoothness", paint ? .945f : 1 - (coat?.clearcoatRoughnessFactor ?? .15f));
            m.SetFloat("_Flakes", paint ? .145f : 0);
            m.SetFloat("_Reflectance", paint ? 1.08f : f.name=="Intake_Shadow" ? .06f :
                f.name=="Rubber_Seals" ? .28f : metallic >= .45f ? .94f : .55f);
        }
        if (illuminated)
        {
            float strength = f.extensions?.KHR_materials_emissive_strength?.emissiveStrength ?? 1;
            if (strength <= 0) strength = 1;
            var e = f.emissiveFactor;
            m.EnableKeyword("_EMISSION");
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.None;
            m.SetColor("_EmissionColor", new Color(e[0]*strength,e[1]*strength,e[2]*strength));
        }
        return m;
    }

    public static Dictionary<string,Material> Bake(string key)
    {
        if (key!="Pickup02" && key!="Cleaner10" && key!="Observer07") throw new ArgumentException(nameof(key));
        string folder = Output + "/" + key;
        string fileName = Path.GetFullPath(Path.Combine(Application.dataPath, "../../../modeling/PVInspection", key, "model", key+".glb"));
        if (!AssetDatabase.IsValidFolder(Output)) AssetDatabase.CreateFolder("Assets","PVFinishes");
        if (!AssetDatabase.IsValidFolder(folder)) AssetDatabase.CreateFolder(Output,key);
        var finishes = new Dictionary<string, Material>(StringComparer.Ordinal);
        using (var file = new BinaryReader(File.OpenRead(fileName)))
        {
            if (file.ReadUInt32()!=0x46546C67 || file.ReadUInt32()!=2 || file.ReadUInt32()!=file.BaseStream.Length)
                throw new InvalidDataException("Invalid glTF 2.0 file " + key);
            int size = file.ReadInt32();
            if (size < 2 || size > file.BaseStream.Length-28 || file.ReadUInt32()!=0x4E4F534A)
                throw new InvalidDataException("Missing glTF JSON chunk");
            var src = JsonUtility.FromJson<Source>(Encoding.UTF8.GetString(file.ReadBytes(size)));
            if (file.ReadInt32()!=file.BaseStream.Length-size-28 || file.ReadUInt32()!=0x004E4942)
                throw new InvalidDataException("Missing glTF binary chunk");
            var white = Array.Find(src.materials, x=>x.name==Paint);
            var orm = AverageOrm(file,src,file.BaseStream.Position,white.pbrMetallicRoughness.metallicRoughnessTexture.index);
            foreach (var f in src.materials)
            {
                if (string.IsNullOrEmpty(f.name) || f.name.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                    throw new InvalidDataException("Invalid vehicle material name");
                string path = folder + "/" + f.name + ".mat";
                var material = AssetDatabase.LoadAssetAtPath<Material>(path);
                if (!material)
                {
                    if (File.Exists(path)) throw new InvalidDataException("Unreadable existing material: " + path);
                    material = Make(f, orm);
                    material.name = f.name;
                    AssetDatabase.CreateAsset(material,path);
                }
                if (!material.shader || material.name!=f.name) throw new InvalidDataException(path);
                finishes.Add(f.name,material);
            }
            Debug.Log($"[PV] {key}: {finishes.Count} PBR finishes, white metal {orm.x:F3}, roughness {orm.y:F3}");
        }
        AssetDatabase.SaveAssets();
        return finishes;
    }
}
