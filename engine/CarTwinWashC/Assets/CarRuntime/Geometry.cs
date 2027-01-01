using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace CarTwin.Runtime
{
    // Each independent rigid part has one mesh. Each material is drawn once per part.
    internal sealed class Geometry
    {
        readonly List<Vector3> vertices = new List<Vector3>();
        readonly List<Vector2> uv = new List<Vector2>();
        readonly Dictionary<Material, List<int>> indices = new Dictionary<Material, List<int>>();
        readonly List<Vector2Int> seams = new List<Vector2Int>();
        public const float Tau = 2f * Mathf.PI;

        public static Transform Node(string name, Transform parent, Vector3 origin)
        {
            var node = new GameObject(name).transform;
            node.SetParent(parent, false);
            node.localPosition = origin;
            return node;
        }

        // The guide points out of the surface at the middle of its parameter domain.
        public void Grid(Material m, int nx, int ny, Func<float, float, Vector3> p,
                         Vector3 guide, bool wrap = false)
        {
            if (!indices.TryGetValue(m, out var triangles))
                indices.Add(m, triangles = new List<int>());

            int start = vertices.Count;
            for (int j = 0; j <= ny; j++)
            {
                for (int i = 0; i <= nx; i++)
                {
                    float u = (float)i / nx, v = (float)j / ny;
                    vertices.Add(p(u, v));
                    uv.Add(new Vector2(u,v));
                }
                if (wrap) seams.Add(new Vector2Int(vertices.Count - 1 - nx, vertices.Count - 1));
            }
            bool flip = Vector3.Dot(guide, Vector3.Cross(p(.501f, .5f) - p(.499f, .5f),
                                                        p(.5f, .501f) - p(.5f, .499f))) < 0;
            for (int j = 0; j < ny; j++)
            for (int i = 0; i < nx; i++)
            {
                int a = start + j * (nx + 1) + i, b = a+1, c = a+nx+1, d = c+1;
                if (flip) { int temp = c; c = b; b = temp; }
                triangles.Add(a); triangles.Add(b); triangles.Add(c);
                triangles.Add(b); triangles.Add(d); triangles.Add(c);
            }
        }

        public void Facet(Material material,Vector3 a,Vector3 b,Vector3 tip)
        {
            if(!indices.TryGetValue(material,out var tris))
                indices.Add(material,tris=new List<int>());
            int n=vertices.Count;
            vertices.Add(a);vertices.Add(tip);vertices.Add(b);
            uv.Add(Vector2.zero);uv.Add(Vector2.up);uv.Add(Vector2.right);
            tris.Add(n);tris.Add(n+1);tris.Add(n+2);
        }

        public void Quad(Material m, Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 guide)
        {
            Grid(m, 1, 1, (u,v) => Vector3.Lerp(Vector3.Lerp(a,b,u), Vector3.Lerp(d,c,u),v),guide);
        }

        public void Box(Material m, Vector3 center, Vector3 size, Quaternion rotation = default)
        {
            if (rotation.Equals(default(Quaternion))) rotation = Quaternion.identity;
            Vector3 x = rotation * Vector3.right * (size.x * .5f);
            Vector3 y = rotation * Vector3.up * (size.y * .5f);
            Vector3 z = rotation * Vector3.forward * (size.z * .5f);
            for (int s = -1; s <= 1; s += 2)
            {
                Face(x*s, y,z); Face(y*s,x,z); Face(z*s,x,y);
            }
            void Face(Vector3 n, Vector3 a, Vector3 b)
            {
                Vector3 o = center + n;
                Quad(m,o-a-b,o+a-b,o+a+b,o-a+b,n);
            }
        }

        public void Oval(Material m, Vector3 center, Vector3 radius, int n = 24)
        {
            Grid(m,n,10,(u,v) => {
                float a = u * Tau, b = (v - .5f) * Mathf.PI;
                return center + Vector3.Scale(radius, new Vector3(Mathf.Cos(a)*Mathf.Cos(b),
                    Mathf.Sin(b), Mathf.Sin(a)*Mathf.Cos(b)));
            },Vector3.left,true);
        }

        public void Tube(Material m, float radius, int n, Func<float,Vector3> path, int sides = 7)
        {
            var tangent = (path(.502f)-path(.498f)).normalized;
            var up = Mathf.Abs(tangent.y) > .8f ? Vector3.forward : Vector3.up;
            Vector3 Point(float u, float v)
            {
                float h = .2f / n;
                Vector3 t = (path(Mathf.Min(1, v+h))-path(Mathf.Max(0,v-h))).normalized;
                Vector3 b = Vector3.Cross(t, up).normalized;
                Vector3 a = Vector3.Cross(b,t);
                return path(v) + radius * (a*Mathf.Cos(u*Tau)+b*Mathf.Sin(u*Tau));
            }
            Grid(m,sides,n,Point,Point(.5f,.5f)-path(.5f),true);
        }

        public void Line(Material m, float radius, Vector3 from, Vector3 to)
        {
            Tube(m,radius,1,t => Vector3.Lerp(from,to,t));
        }

        public Transform Bake(string name, Transform parent, Vector3 pivot = default)
        {
            Transform node = Node(name, parent, pivot);
            var mesh = new Mesh {name = name};
            if (vertices.Count >= 65535) mesh.indexFormat = IndexFormat.UInt32;
            for (int i=0; i<vertices.Count; ++i) vertices[i] -= pivot;
            mesh.SetVertices(vertices);
            mesh.SetUVs(0,uv);
            mesh.subMeshCount = indices.Count;
            var materials = new Material[indices.Count];
            int k = 0;
            foreach(var entry in indices)
            {
                materials[k] = entry.Key;
                mesh.SetTriangles(entry.Value, k++, false);
            }
            mesh.RecalculateBounds();
            mesh.RecalculateNormals();
            if (seams.Count > 0)
            {
                var normals = mesh.normals;
                foreach(var pair in seams)
                {
                    var normal = (normals[pair.x]+normals[pair.y]).normalized;
                    normals[pair.x] = normals[pair.y] = normal;
                }
                mesh.normals = normals;
            }
            mesh.UploadMeshData(true);
            node.gameObject.AddComponent<MeshFilter>().sharedMesh = mesh;
            var renderer = node.gameObject.AddComponent<MeshRenderer>();
            renderer.sharedMaterials = materials;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            renderer.lightProbeUsage = LightProbeUsage.Off;
            return node;
        }
    }
}
