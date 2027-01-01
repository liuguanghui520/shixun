using System;
using System.IO;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

// Build-time only. tools/pv_geometry.py resolves GLB accessors and converts all
// channels to Unity coordinates. Only the referenced native meshes ship.
public static class RSGeometry
{



    static int Count(BinaryReader reader, int limit)
    {
        int n = reader.ReadInt32();
        if (n <= 0 || n > limit) throw new InvalidDataException("Bad PV geometry field: " + n);
        return n;
    }

    static string Label(BinaryReader reader)
    {
        int n = Count(reader, 1024);
        var bytes = reader.ReadBytes(n);
        if (bytes.Length != n) throw new EndOfStreamException();
        return Encoding.UTF8.GetString(bytes);
    }

    static Vector3 Read3(BinaryReader r) => new Vector3(r.ReadSingle(), r.ReadSingle(), r.ReadSingle());

    public static GameObject Create(string key, Func<string, Material> resolve)
    {
        string Folder="Assets/PVInput/"+key, MeshFolder=Folder+"/Meshes";
        if (resolve == null) throw new ArgumentNullException(nameof(resolve));
        if (!AssetDatabase.IsValidFolder(MeshFolder))
            AssetDatabase.CreateFolder(Folder, "Meshes");
        string path = Path.Combine(Application.dataPath, "PVInput",key,"Vehicle.bytes");
        using (var r = new BinaryReader(File.OpenRead(path)))
        {
            if (r.ReadUInt32() != 0x314D5352u) throw new InvalidDataException("Run tools/pv_geometry.py");
            int n = Count(r, 65536);
            int meshCount = Count(r, 65536);
            var nodes = new GameObject[n];
            var parents = new int[n];
            var meshIds = new int[n];
            var meshes = new Mesh[meshCount];
            var materials = new Material[meshCount][];
            GameObject root = null;
            try
            {
                for (int i = 0; i < n; ++i)
                {
                    var go = nodes[i] = new GameObject(Label(r));
                    parents[i] = r.ReadInt32();
                    meshIds[i] = r.ReadInt32();
                    go.transform.localPosition = Read3(r);
                    go.transform.localRotation = new Quaternion(r.ReadSingle(), r.ReadSingle(), r.ReadSingle(), r.ReadSingle());
                    go.transform.localScale = Read3(r);
                }
                for (int i = 0; i < n; ++i)
                {
                    if (parents[i] >= 0)
                        nodes[i].transform.SetParent(nodes[parents[i]].transform, false);
                    else if (root != null)
                        throw new InvalidDataException("Multiple roots");
                    else root = nodes[i];
                }
                if (!root || root.name != key) throw new InvalidDataException("Missing vehicle root");
                int triangles = 0, vertices = 0, groups = 0;
                AssetDatabase.StartAssetEditing();
                try
                {
                    for (int i = 0; i < meshCount; ++i)
                    {
                        string label = Label(r);
                        int size = Count(r, 4000000);
                        int subCount = Count(r, 256);
                        vertices += size;
                        groups += subCount;
                        var points = new Vector3[size];
                        var normals = new Vector3[size];
                        var uv = new Vector2[size];
                        for (int k = 0; k < size; ++k)
                        {
                            points[k] = Read3(r);
                            normals[k] = Read3(r);
                            uv[k] = new Vector2(r.ReadSingle(), r.ReadSingle());
                        }
                        string asset = MeshFolder + "/RS_" + i.ToString("000") + ".asset";
                        var mesh = AssetDatabase.LoadAssetAtPath<Mesh>(asset);
                        bool create = !mesh;
                        if (create) mesh = new Mesh();
                        else mesh.Clear(false);
                        mesh.name = label;
                        mesh.indexFormat = size < 65536 ? IndexFormat.UInt16 : IndexFormat.UInt32;
                        mesh.vertices = points;
                        mesh.normals = normals;
                        mesh.uv = uv;
                        mesh.subMeshCount = subCount;
                        var slots = new Material[subCount];
                        for (int j = 0; j < subCount; ++j)
                        {
                            var name = Label(r);
                            var mat = resolve(name);
                            if (!mat) throw new InvalidDataException("Unresolved material: " + name);
                            slots[j] = mat;
                            int indexCount = Count(r, 12000000);
                            if (indexCount % 3 != 0) throw new InvalidDataException(label);
                            var ids = new int[indexCount];
                            for (int k = 0; k < indexCount; ++k)
                            {
                                int value = r.ReadInt32();
                                if ((uint)value >= (uint)size) throw new InvalidDataException(label);
                                ids[k] = value;
                            }
                            mesh.SetTriangles(ids, j, false);
                            triangles += indexCount / 3;
                        }
                        mesh.RecalculateBounds();
                        if (create) AssetDatabase.CreateAsset(mesh, asset);
                        else EditorUtility.SetDirty(mesh);
                        materials[i] = slots;
                        meshes[i] = mesh;
                    }
                }
                finally { AssetDatabase.StopAssetEditing(); }
                if (r.BaseStream.Position != r.BaseStream.Length)
                    throw new InvalidDataException("Extra data after final PV mesh");
                for (int i = 0; i < n; ++i)
                {
                    int k = meshIds[i];
                    if (k < 0) continue;
                    nodes[i].AddComponent<MeshFilter>().sharedMesh = meshes[k];
                    nodes[i].AddComponent<MeshRenderer>().sharedMaterials = materials[k];
                }
                AssetDatabase.SaveAssets();
                Debug.Log($"[RSGeometry] {n} nodes, {meshCount} meshes, {groups} groups, {vertices} vertices, {triangles} triangles");
                return root;
            }
            catch
            {
                foreach (var node in nodes) if (node) UnityEngine.Object.DestroyImmediate(node);
                throw;
            }
        }
    }
}
