using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Threading.Tasks;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

// Only the prefab and its dependencies enter the WebGPU player. Sources stay editable.
public static class RSModelEditor
{
    static string Input;
    const string Output = "Assets/Resources/PV";
    static string CombinedFolder => Input + "Meshes/Combined";
    const int InteriorDetailLayer = 29;
    const int ExpectedTriangles = 568000; // initial BVH capacity
    const string BakeCacheVersion = "S3-BVH-v1";
    const int AoRayCount = 24;
    const float AoMaxDist = 0.85f;
    const float AoOriginOffset = 0.003f;
    const float WindowEdgeRange = 0.055f;
    const byte BakedAlphaMagic = 128;
    const uint BakeCacheMagic = 0x32535352u; // "RSS2"
    const int BakeCacheFormatVersion = 1;
    const int MaxBvhDepth = 48;
    const int BvhLeafSize = 6;
    const int AoChunkSize = 1024;

    static readonly HashSet<string> NoShadowExteriorMaterials = new HashSet<string>(StringComparer.Ordinal) {
        "Crest_Gold", "RS_Wheel_Marking", "RS_Wheel_RubberType"
    };

    readonly struct BatchKey : IEquatable<BatchKey>
    {
        public readonly Transform DomainRoot;
        public readonly Material Material;
        public readonly int Layer;
        public readonly bool CastShadows;

        public BatchKey(Transform domainRoot, Material material, int layer, bool castShadows)
        {
            DomainRoot = domainRoot;
            Material = material;
            Layer = layer;
            CastShadows = castShadows;
        }

        public bool Equals(BatchKey other) =>
            DomainRoot == other.DomainRoot && Material == other.Material &&
            Layer == other.Layer && CastShadows == other.CastShadows;

        public override bool Equals(object obj) => obj is BatchKey other && Equals(other);

        public override int GetHashCode()
        {
            unchecked
            {
                int hash = DomainRoot ? DomainRoot.GetInstanceID() : 0;
                hash = hash * 397 ^ (Material ? Material.GetInstanceID() : 0);
                hash = hash * 397 ^ Layer;
                return hash * 397 ^ (CastShadows ? 1 : 0);
            }
        }
    }

    sealed class BatchEntry
    {
        public MeshRenderer Renderer;
        public Mesh Mesh;
        public int SubMeshIndex;
    }

    sealed class BatchBucket
    {
        public BatchKey Key;
        public readonly List<BatchEntry> Entries = new List<BatchEntry>();
    }

    sealed class MeshCache
    {
        public Vector3[] Vertices;
        public Vector3[] Normals;
        public Vector2[] Uvs;
    }

    struct BvhTri
    {
        public float V0x, V0y, V0z;
        public float E1x, E1y, E1z;
        public float E2x, E2y, E2z;
        public float MinX, MinY, MinZ;
        public float MaxX, MaxY, MaxZ;
        public float Cx, Cy, Cz;
    }

    struct BvhNode
    {
        public float MinX, MinY, MinZ;
        public float MaxX, MaxY, MaxZ;
        public int LeftOrFirst;
        public int Right;
        public int Count;
    }

    struct BuildTask
    {
        public int NodeIndex;
        public int Start;
        public int End;
        public int Depth;
    }

    readonly struct EdgeSeg
    {
        public readonly Vector3 A;
        public readonly Vector3 AB;
        public readonly float InvLenSq;

        public EdgeSeg(Vector3 a, Vector3 b)
        {
            A = a;
            AB = b - a;
            float lenSq = AB.sqrMagnitude;
            InvLenSq = lenSq > 1e-12f ? 1f / lenSq : 0f;
        }
    }

    readonly struct QuantKey : IEquatable<QuantKey>
    {
        public readonly int X, Y, Z;

        public QuantKey(Vector3 p)
        {
            X = Mathf.RoundToInt(p.x * 10000f);
            Y = Mathf.RoundToInt(p.y * 10000f);
            Z = Mathf.RoundToInt(p.z * 10000f);
        }

        public bool Equals(QuantKey other) => X == other.X && Y == other.Y && Z == other.Z;
        public override bool Equals(object obj) => obj is QuantKey other && Equals(other);

        public override int GetHashCode()
        {
            unchecked
            {
                int h = X;
                h = h * 397 ^ Y;
                return h * 397 ^ Z;
            }
        }
    }

    struct EdgeInfo
    {
        public int Count;
        public int A;
        public int B;
    }

    sealed class BakeJob
    {
        public Mesh Mesh;
        public string HierarchyPath;
        public string AssetPath;
        public bool IsWindow;
        public bool IsOccluder;
        public int VertexCount;
        public int TriangleCount;
        public Vector3[] LocalVertices;
        public Vector3[] LocalNormals;
        public Vector2[] Uvs;
        public int[] Indices;
        public Vector3[] CarVertices;
        public Vector3[] CarNormals;
        public EdgeSeg[] WindowBoundary;
        public Vector4[] Tangents;
        public Color32[] Colors;
    }

    readonly struct WorkChunk
    {
        public readonly int JobIndex;
        public readonly int Start;
        public readonly int End;

        public WorkChunk(int jobIndex, int start, int end)
        {
            JobIndex = jobIndex;
            Start = start;
            End = end;
        }
    }

    static bool IsFinite(float v) => !float.IsNaN(v) && !float.IsInfinity(v);
    static bool IsFinite(Vector3 v) => IsFinite(v.x) && IsFinite(v.y) && IsFinite(v.z);
    static float ClampF(float v, float min, float max) => v < min ? min : (v > max ? max : v);

    static byte ToByte01(float v)
    {
        int i = (int)Math.Round(ClampF(v, 0f, 1f) * 255.0);
        return (byte)(i < 0 ? 0 : (i > 255 ? 255 : i));
    }

    static string GetHierarchyPath(Transform t, Transform root)
    {
        if (t == root) return root.name;
        var parts = new List<string>();
        while (t != null && t != root)
        {
            parts.Add(t.name);
            t = t.parent;
        }
        parts.Add(root.name);
        parts.Reverse();
        return string.Join("/", parts);
    }

    static Vector3[] BuildHemisphereSamples(int count)
    {
        var dirs = new Vector3[count];
        double goldenAngle = Math.PI * (3.0 - Math.Sqrt(5.0));
        for (int k = 0; k < count; k++)
        {
            double u = (k + 0.5) / count;
            double r = Math.Sqrt(u);
            double theta = k * goldenAngle;
            dirs[k] = new Vector3(
                (float)(r * Math.Cos(theta)),
                (float)(r * Math.Sin(theta)),
                (float)Math.Sqrt(1.0 - u));
        }
        return dirs;
    }

    static void BuildBvh(List<BvhTri> rawTris, out BvhNode[] nodes, out BvhTri[] sortedTris)
    {
        int n = rawTris.Count;
        if (n == 0)
        {
            nodes = Array.Empty<BvhNode>();
            sortedTris = Array.Empty<BvhTri>();
            return;
        }

        var order = new int[n];
        for (int i = 0; i < n; i++) order[i] = i;

        var nodeList = new List<BvhNode>(Math.Max(16, n * 2 / BvhLeafSize + 16));
        nodeList.Add(default);
        var stack = new Stack<BuildTask>(64);
        stack.Push(new BuildTask { NodeIndex = 0, Start = 0, End = n, Depth = 0 });

        while (stack.Count > 0)
        {
            var task = stack.Pop();
            int start = task.Start;
            int end = task.End;
            int count = end - start;

            float minX = float.PositiveInfinity, minY = float.PositiveInfinity, minZ = float.PositiveInfinity;
            float maxX = float.NegativeInfinity, maxY = float.NegativeInfinity, maxZ = float.NegativeInfinity;
            float cMinX = float.PositiveInfinity, cMinY = float.PositiveInfinity, cMinZ = float.PositiveInfinity;
            float cMaxX = float.NegativeInfinity, cMaxY = float.NegativeInfinity, cMaxZ = float.NegativeInfinity;

            for (int i = start; i < end; i++)
            {
                var tri = rawTris[order[i]];
                if (tri.MinX < minX) minX = tri.MinX;
                if (tri.MinY < minY) minY = tri.MinY;
                if (tri.MinZ < minZ) minZ = tri.MinZ;
                if (tri.MaxX > maxX) maxX = tri.MaxX;
                if (tri.MaxY > maxY) maxY = tri.MaxY;
                if (tri.MaxZ > maxZ) maxZ = tri.MaxZ;
                if (tri.Cx < cMinX) cMinX = tri.Cx;
                if (tri.Cy < cMinY) cMinY = tri.Cy;
                if (tri.Cz < cMinZ) cMinZ = tri.Cz;
                if (tri.Cx > cMaxX) cMaxX = tri.Cx;
                if (tri.Cy > cMaxY) cMaxY = tri.Cy;
                if (tri.Cz > cMaxZ) cMaxZ = tri.Cz;
            }

            if (count <= BvhLeafSize || task.Depth >= MaxBvhDepth)
            {
                nodeList[task.NodeIndex] = new BvhNode {
                    MinX = minX, MinY = minY, MinZ = minZ,
                    MaxX = maxX, MaxY = maxY, MaxZ = maxZ,
                    LeftOrFirst = start, Right = 0, Count = count
                };
                continue;
            }

            float extX = cMaxX - cMinX;
            float extY = cMaxY - cMinY;
            float extZ = cMaxZ - cMinZ;
            int axis = extX >= extY && extX >= extZ ? 0 : (extY >= extZ ? 1 : 2);
            float maxExt = axis == 0 ? extX : (axis == 1 ? extY : extZ);

            int mid = (start + end) >> 1;
            if (maxExt > 1e-6f)
            {
                float split = axis == 0 ? 0.5f * (cMinX + cMaxX)
                    : (axis == 1 ? 0.5f * (cMinY + cMaxY) : 0.5f * (cMinZ + cMaxZ));
                int i = start;
                int j = end - 1;
                while (i <= j)
                {
                    var tri = rawTris[order[i]];
                    float cVal = axis == 0 ? tri.Cx : (axis == 1 ? tri.Cy : tri.Cz);
                    if (cVal < split)
                    {
                        i++;
                    }
                    else
                    {
                        int tmp = order[i];
                        order[i] = order[j];
                        order[j] = tmp;
                        j--;
                    }
                }
                if (i > start && i < end) mid = i;
            }

            int leftIdx = nodeList.Count;
            nodeList.Add(default);
            int rightIdx = nodeList.Count;
            nodeList.Add(default);

            nodeList[task.NodeIndex] = new BvhNode {
                MinX = minX, MinY = minY, MinZ = minZ,
                MaxX = maxX, MaxY = maxY, MaxZ = maxZ,
                LeftOrFirst = leftIdx, Right = rightIdx, Count = 0
            };

            stack.Push(new BuildTask { NodeIndex = rightIdx, Start = mid, End = end, Depth = task.Depth + 1 });
            stack.Push(new BuildTask { NodeIndex = leftIdx, Start = start, End = mid, Depth = task.Depth + 1 });
        }

        nodes = nodeList.ToArray();
        sortedTris = new BvhTri[n];
        for (int i = 0; i < n; i++) sortedTris[i] = rawTris[order[i]];
    }

    static bool IntersectBox(in BvhNode n, float ox, float oy, float oz, float invX, float invY, float invZ, float maxT)
    {
        float tx1 = (n.MinX - ox) * invX;
        float tx2 = (n.MaxX - ox) * invX;
        float tmin = tx1 < tx2 ? tx1 : tx2;
        float tmax = tx1 > tx2 ? tx1 : tx2;

        float ty1 = (n.MinY - oy) * invY;
        float ty2 = (n.MaxY - oy) * invY;
        float tymin = ty1 < ty2 ? ty1 : ty2;
        float tymax = ty1 > ty2 ? ty1 : ty2;
        if (tymin > tmin) tmin = tymin;
        if (tymax < tmax) tmax = tymax;

        float tz1 = (n.MinZ - oz) * invZ;
        float tz2 = (n.MaxZ - oz) * invZ;
        float tzmin = tz1 < tz2 ? tz1 : tz2;
        float tzmax = tz1 > tz2 ? tz1 : tz2;
        if (tzmin > tmin) tmin = tzmin;
        if (tzmax < tmax) tmax = tzmax;

        float enter = tmin > 0f ? tmin : 0f;
        return tmax >= enter && enter <= maxT;
    }

    static float TraceBvh(BvhNode[] nodes, BvhTri[] tris, float ox, float oy, float oz,
        float dx, float dy, float dz, float maxDist, int[] stack)
    {
        float bestT = maxDist;
        // Virtual ground occlusion plane at y = 0.0m within maxDist.
        if (dy < -1e-6f)
        {
            if (oy > 0f)
            {
                float tGround = -oy / dy;
                if (tGround > 1e-4f && tGround < bestT) bestT = tGround;
            }
            else if (bestT > 0.01f)
            {
                bestT = 0.01f;
            }
        }
        if (nodes.Length == 0) return bestT;

        float invX = Math.Abs(dx) > 1e-8f ? 1f / dx : (dx >= 0f ? 1e30f : -1e30f);
        float invY = Math.Abs(dy) > 1e-8f ? 1f / dy : (dy >= 0f ? 1e30f : -1e30f);
        float invZ = Math.Abs(dz) > 1e-8f ? 1f / dz : (dz >= 0f ? 1e30f : -1e30f);

        int sp = 0;
        stack[sp++] = 0;
        while (sp > 0)
        {
            int idx = stack[--sp];
            ref readonly BvhNode node = ref nodes[idx];
            if (!IntersectBox(in node, ox, oy, oz, invX, invY, invZ, bestT)) continue;

            if (node.Count > 0)
            {
                int end = node.LeftOrFirst + node.Count;
                for (int i = node.LeftOrFirst; i < end; i++)
                {
                    ref readonly BvhTri tri = ref tris[i];
                    // Double-sided Möller-Trumbore intersection.
                    float px = dy * tri.E2z - dz * tri.E2y;
                    float py = dz * tri.E2x - dx * tri.E2z;
                    float pz = dx * tri.E2y - dy * tri.E2x;
                    float det = tri.E1x * px + tri.E1y * py + tri.E1z * pz;
                    if (det > -1e-8f && det < 1e-8f) continue;

                    float invDet = 1f / det;
                    float tx = ox - tri.V0x;
                    float ty = oy - tri.V0y;
                    float tz = oz - tri.V0z;
                    float u = (tx * px + ty * py + tz * pz) * invDet;
                    if (u < 0f || u > 1f) continue;

                    float qx = ty * tri.E1z - tz * tri.E1y;
                    float qy = tz * tri.E1x - tx * tri.E1z;
                    float qz = tx * tri.E1y - ty * tri.E1x;
                    float v = (dx * qx + dy * qy + dz * qz) * invDet;
                    if (v < 0f || u + v > 1f) continue;

                    float t = (tri.E2x * qx + tri.E2y * qy + tri.E2z * qz) * invDet;
                    if (t > 1e-4f && t < bestT) bestT = t;
                }
            }
            else if (sp <= stack.Length - 2)
            {
                stack[sp++] = node.Right;
                stack[sp++] = node.LeftOrFirst;
            }
        }
        return bestT;
    }

    static EdgeSeg[] ExtractWindowBoundary(Vector3[] carVerts, int[] indices)
    {
        var posToCluster = new Dictionary<QuantKey, int>(carVerts.Length);
        var clusterId = new int[carVerts.Length];
        int nextCluster = 0;
        for (int i = 0; i < carVerts.Length; i++)
        {
            var key = new QuantKey(carVerts[i]);
            if (!posToCluster.TryGetValue(key, out int id))
            {
                id = nextCluster++;
                posToCluster.Add(key, id);
            }
            clusterId[i] = id;
        }

        var edgeMap = new Dictionary<long, EdgeInfo>(indices.Length);
        void AddEdge(int i0, int i1)
        {
            int c0 = clusterId[i0];
            int c1 = clusterId[i1];
            if (c0 == c1) return;
            int lo = c0 < c1 ? c0 : c1;
            int hi = c0 < c1 ? c1 : c0;
            long key = ((long)lo << 32) | (uint)hi;
            if (edgeMap.TryGetValue(key, out var info))
            {
                info.Count++;
                edgeMap[key] = info;
            }
            else
            {
                edgeMap.Add(key, new EdgeInfo { Count = 1, A = i0, B = i1 });
            }
        }

        for (int i = 0; i < indices.Length; i += 3)
        {
            AddEdge(indices[i], indices[i + 1]);
            AddEdge(indices[i + 1], indices[i + 2]);
            AddEdge(indices[i + 2], indices[i]);
        }

        var segments = new List<EdgeSeg>();
        foreach (var info in edgeMap.Values)
        {
            if (info.Count != 1) continue;
            var seg = new EdgeSeg(carVerts[info.A], carVerts[info.B]);
            if (seg.InvLenSq > 0f) segments.Add(seg);
        }
        return segments.ToArray();
    }

    static float ComputeBoundaryDistance(Vector3 p, EdgeSeg[] segments)
    {
        float minDistSq = float.PositiveInfinity;
        for (int i = 0; i < segments.Length; i++)
        {
            ref readonly EdgeSeg seg = ref segments[i];
            float t = ClampF(
                (p.x - seg.A.x) * seg.AB.x + (p.y - seg.A.y) * seg.AB.y + (p.z - seg.A.z) * seg.AB.z,
                0f, float.PositiveInfinity);
            t *= seg.InvLenSq;
            if (t > 1f) t = 1f;
            float dx = p.x - (seg.A.x + seg.AB.x * t);
            float dy = p.y - (seg.A.y + seg.AB.y * t);
            float dz = p.z - (seg.A.z + seg.AB.z * t);
            float dSq = dx * dx + dy * dy + dz * dz;
            if (dSq < minDistSq) minDistSq = dSq;
        }
        return minDistSq < float.PositiveInfinity ? (float)Math.Sqrt(minDistSq) : WindowEdgeRange;
    }

    static Vector4[] ComputeTangents(BakeJob job)
    {
        int vCount = job.VertexCount;
        var tan1 = new Vector3[vCount];
        var tan2 = new Vector3[vCount];
        var verts = job.LocalVertices;
        var norms = job.LocalNormals;
        var uvs = job.Uvs;
        var indices = job.Indices;
        bool hasUvs = uvs != null && uvs.Length == vCount;
        bool hasNorms = norms != null && norms.Length == vCount;

        if (hasUvs)
        {
            for (int i = 0; i < indices.Length; i += 3)
            {
                int i0 = indices[i];
                int i1 = indices[i + 1];
                int i2 = indices[i + 2];

                Vector3 v0 = verts[i0], v1 = verts[i1], v2 = verts[i2];
                Vector2 w0 = uvs[i0], w1 = uvs[i1], w2 = uvs[i2];

                double x1 = v1.x - v0.x, x2 = v2.x - v0.x;
                double y1 = v1.y - v0.y, y2 = v2.y - v0.y;
                double z1 = v1.z - v0.z, z2 = v2.z - v0.z;
                double s1 = w1.x - w0.x, s2 = w2.x - w0.x;
                double t1 = w1.y - w0.y, t2 = w2.y - w0.y;

                double denom = s1 * t2 - s2 * t1;
                if (Math.Abs(denom) <= 1e-9 || double.IsNaN(denom) || double.IsInfinity(denom)) continue;

                double r = 1.0 / denom;
                double sdx = (t2 * x1 - t1 * x2) * r;
                double sdy = (t2 * y1 - t1 * y2) * r;
                double sdz = (t2 * z1 - t1 * z2) * r;
                double tdx = (s1 * x2 - s2 * x1) * r;
                double tdy = (s1 * y2 - s2 * y1) * r;
                double tdz = (s1 * z2 - s2 * z1) * r;

                double sLenSq = sdx * sdx + sdy * sdy + sdz * sdz;
                double tLenSq = tdx * tdx + tdy * tdy + tdz * tdz;
                if (sLenSq < 1e-16 || sLenSq > 1e16 || tLenSq < 1e-16 || tLenSq > 1e16 ||
                    double.IsNaN(sLenSq) || double.IsNaN(tLenSq)) continue;

                // Normalize per-triangle basis before accumulating to prevent tiny-UV triangles from dominating.
                double invS = 1.0 / Math.Sqrt(sLenSq);
                double invT = 1.0 / Math.Sqrt(tLenSq);
                Vector3 sDir = new Vector3((float)(sdx * invS), (float)(sdy * invS), (float)(sdz * invS));
                Vector3 tDir = new Vector3((float)(tdx * invT), (float)(tdy * invT), (float)(tdz * invT));

                tan1[i0] += sDir; tan1[i1] += sDir; tan1[i2] += sDir;
                tan2[i0] += tDir; tan2[i1] += tDir; tan2[i2] += tDir;
            }
        }

        var result = new Vector4[vCount];
        for (int i = 0; i < vCount; i++)
        {
            Vector3 n = hasNorms ? norms[i] : Vector3.up;
            float nSq = n.x * n.x + n.y * n.y + n.z * n.z;
            if (nSq <= 1e-12f || !IsFinite(n)) n = Vector3.up;
            else
            {
                float invN = 1f / (float)Math.Sqrt(nSq);
                n = new Vector3(n.x * invN, n.y * invN, n.z * invN);
            }

            Vector3 tRaw = tan1[i];
            float dot = n.x * tRaw.x + n.y * tRaw.y + n.z * tRaw.z;
            float tx = tRaw.x - n.x * dot;
            float ty = tRaw.y - n.y * dot;
            float tz = tRaw.z - n.z * dot;
            float tSq = tx * tx + ty * ty + tz * tz;

            if (tSq <= 1e-12f || !IsFinite(tx) || !IsFinite(ty) || !IsFinite(tz))
            {
                float ax = Math.Abs(n.y) < 0.9f ? 0f : 1f;
                float ay = Math.Abs(n.y) < 0.9f ? 1f : 0f;
                // Cross(refAxis, n)
                tx = ay * n.z;
                ty = -ax * n.z;
                tz = ax * n.y - ay * n.x;
                float fLen = (float)Math.Sqrt(tx * tx + ty * ty + tz * tz);
                float invF = fLen > 1e-12f ? 1f / fLen : 1f;
                result[i] = new Vector4(tx * invF, ty * invF, tz * invF, 1f);
            }
            else
            {
                float invT = 1f / (float)Math.Sqrt(tSq);
                tx *= invT; ty *= invT; tz *= invT;
                // Handedness: dot(cross(n, tan1), tan2) < 0 ? -1 : 1
                float cx = n.y * tRaw.z - n.z * tRaw.y;
                float cy = n.z * tRaw.x - n.x * tRaw.z;
                float cz = n.x * tRaw.y - n.y * tRaw.x;
                Vector3 bRaw = tan2[i];
                float handedness = (cx * bRaw.x + cy * bRaw.y + cz * bRaw.z) < 0f ? -1f : 1f;
                result[i] = new Vector4(tx, ty, tz, handedness);
            }
        }
        return result;
    }

    static string ComputeBakeCacheHash(List<BakeJob> jobs)
    {
        using (var sha = SHA256.Create())
        {
            void FeedString(string value)
            {
                var bytes = Encoding.UTF8.GetBytes(value ?? string.Empty);
                var len = BitConverter.GetBytes(bytes.Length);
                sha.TransformBlock(len, 0, len.Length, null, 0);
                sha.TransformBlock(bytes, 0, bytes.Length, null, 0);
            }

            void FeedInt(int value)
            {
                var b = BitConverter.GetBytes(value);
                sha.TransformBlock(b, 0, b.Length, null, 0);
            }

            void FeedFloat(float value)
            {
                var b = BitConverter.GetBytes(value);
                sha.TransformBlock(b, 0, b.Length, null, 0);
            }

            FeedString(BakeCacheVersion);
            FeedInt(AoRayCount);
            FeedFloat(AoMaxDist);
            FeedFloat(AoOriginOffset);
            FeedFloat(WindowEdgeRange);
            FeedInt(BakedAlphaMagic);

            string sourcePath = Path.GetFullPath(Input+"Vehicle.bytes");
            byte[] sourceBytes = File.ReadAllBytes(sourcePath);
            FeedInt(sourceBytes.Length);
            sha.TransformBlock(sourceBytes, 0, sourceBytes.Length, null, 0);

            FeedInt(jobs.Count);
            for (int i = 0; i < jobs.Count; i++)
            {
                var j = jobs[i];
                FeedString(j.HierarchyPath);
                FeedString(j.AssetPath);
                FeedInt(j.VertexCount);
                FeedInt(j.TriangleCount);
                FeedInt(j.IsWindow ? 1 : 0);
                FeedInt(j.IsOccluder ? 1 : 0);
            }

            sha.TransformFinalBlock(Array.Empty<byte>(), 0, 0);
            var digest = sha.Hash;
            var sb = new StringBuilder(16);
            for (int i = 0; i < 8; i++) sb.Append(digest[i].ToString("x2"));
            return sb.ToString();
        }
    }

    static bool TryLoadBakeCache(string cachePath, List<BakeJob> jobs)
    {
        if (!File.Exists(cachePath)) return false;
        try
        {
            using (var fs = File.OpenRead(cachePath))
            using (var r = new BinaryReader(fs))
            {
                if (r.ReadUInt32() != BakeCacheMagic) return false;
                if (r.ReadInt32() != BakeCacheFormatVersion) return false;
                if (r.ReadInt32() != jobs.Count) return false;

                for (int i = 0; i < jobs.Count; i++)
                {
                    var job = jobs[i];
                    int vCount = r.ReadInt32();
                    if (vCount != job.VertexCount) return false;

                    var colors = new Color32[vCount];
                    byte[] cBytes = r.ReadBytes(vCount * 4);
                    if (cBytes.Length != vCount * 4) return false;
                    for (int v = 0; v < vCount; v++)
                    {
                        int o = v * 4;
                        byte a = cBytes[o + 3];
                        if (a != BakedAlphaMagic) return false;
                        colors[v] = new Color32(cBytes[o], cBytes[o + 1], cBytes[o + 2], a);
                    }

                    var tangents = new Vector4[vCount];
                    if (fs.Length - fs.Position < (long)vCount * 16) return false;
                    for (int v = 0; v < vCount; v++)
                    {
                        float tx = r.ReadSingle();
                        float ty = r.ReadSingle();
                        float tz = r.ReadSingle();
                        float tw = r.ReadSingle();
                        if (!IsFinite(tx) || !IsFinite(ty) || !IsFinite(tz) || !IsFinite(tw)) return false;
                        tangents[v] = new Vector4(tx, ty, tz, tw);
                    }

                    job.Colors = colors;
                    job.Tangents = tangents;
                }

                if (fs.Position != fs.Length) return false;
            }
            return true;
        }
        catch (Exception e)
        {
            Debug.LogWarning("[RS] Ignored invalid AO cache: " + e.Message);
            return false;
        }
    }

    static void SaveBakeCache(string cachePath, List<BakeJob> jobs)
    {
        string dir = Path.GetDirectoryName(cachePath);
        if (!string.IsNullOrEmpty(dir)) Directory.CreateDirectory(dir);
        string tmpPath = cachePath + ".tmp";
        using (var fs = File.Create(tmpPath))
        using (var w = new BinaryWriter(fs))
        {
            w.Write(BakeCacheMagic);
            w.Write(BakeCacheFormatVersion);
            w.Write(jobs.Count);
            for (int i = 0; i < jobs.Count; i++)
            {
                var job = jobs[i];
                int vCount = job.VertexCount;
                w.Write(vCount);

                var cBytes = new byte[vCount * 4];
                for (int v = 0; v < vCount; v++)
                {
                    int o = v * 4;
                    var c = job.Colors[v];
                    cBytes[o] = c.r;
                    cBytes[o + 1] = c.g;
                    cBytes[o + 2] = c.b;
                    cBytes[o + 3] = c.a;
                }
                w.Write(cBytes);

                for (int v = 0; v < vCount; v++)
                {
                    var tan = job.Tangents[v];
                    w.Write(tan.x);
                    w.Write(tan.y);
                    w.Write(tan.z);
                    w.Write(tan.w);
                }
            }
        }
        if (File.Exists(cachePath)) File.Delete(cachePath);
        File.Move(tmpPath, cachePath);
    }

    static void EnsureUniqueMeshes(GameObject model, HashSet<string> activeCombinedPaths)
    {
        var seen = new HashSet<Mesh>();
        int uniqueIndex = 0;
        var renderers = model.GetComponentsInChildren<MeshRenderer>(true)
            .OrderBy(r => GetHierarchyPath(r.transform, model.transform), StringComparer.Ordinal)
            .ThenBy(r => AssetDatabase.GetAssetPath(r.GetComponent<MeshFilter>().sharedMesh), StringComparer.Ordinal)
            .ToArray();

        AssetDatabase.StartAssetEditing();
        try
        {
            foreach (var r in renderers)
            {
                var mf = r.GetComponent<MeshFilter>();
                var mesh = mf ? mf.sharedMesh : null;
                if (!mesh) throw new InvalidDataException("Missing mesh on renderer " + r.name);
                if (seen.Add(mesh)) continue;

                string assetPath = $"{CombinedFolder}/RSC_U_{uniqueIndex:000}.asset";
                uniqueIndex++;
                activeCombinedPaths.Add(assetPath);

                var existing = AssetDatabase.LoadAssetAtPath<Mesh>(assetPath);
                Mesh clone;
                bool createAsset = !existing;
                if (createAsset)
                {
                    clone = UnityEngine.Object.Instantiate(mesh);
                    clone.name = mesh.name + "_Unique";
                    AssetDatabase.CreateAsset(clone, assetPath);
                }
                else
                {
                    existing.Clear(false);
                    existing.name = mesh.name + "_Unique";
                    existing.indexFormat = mesh.indexFormat;
                    existing.vertices = mesh.vertices;
                    existing.normals = mesh.normals;
                    existing.uv = mesh.uv;
                    existing.subMeshCount = mesh.subMeshCount;
                    for (int s = 0; s < mesh.subMeshCount; s++)
                        existing.SetTriangles(mesh.GetTriangles(s), s, false);
                    existing.RecalculateBounds();
                    EditorUtility.SetDirty(existing);
                    clone = existing;
                }
                mf.sharedMesh = clone;
                seen.Add(clone);
            }
        }
        finally { AssetDatabase.StopAssetEditing(); }
    }

    static void BakeVertexAttributes(GameObject model, MeshRenderer[] finalRenderers)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        var ordered = finalRenderers
            .OrderBy(r => GetHierarchyPath(r.transform, model.transform), StringComparer.Ordinal)
            .ThenBy(r => AssetDatabase.GetAssetPath(r.GetComponent<MeshFilter>().sharedMesh), StringComparer.Ordinal)
            .ToArray();

        var jobs = new List<BakeJob>(ordered.Length);
        var uniqueCheck = new HashSet<Mesh>();
        Matrix4x4 modelWorldToLocal = model.transform.worldToLocalMatrix;
        int totalVerts = 0;

        foreach (var r in ordered)
        {
            var mf = r.GetComponent<MeshFilter>();
            var mesh = mf ? mf.sharedMesh : null;
            if (!mesh) throw new InvalidDataException("Missing mesh on renderer " + r.name);
            if (!uniqueCheck.Add(mesh))
                throw new InvalidDataException("Shared mesh detected before AO bake: " + mesh.name);

            int vCount = mesh.vertexCount;
            totalVerts += vCount;
            int triCount = 0;
            for (int s = 0; s < mesh.subMeshCount; s++) triCount += (int)mesh.GetIndexCount(s) / 3;

            bool isWin = IsWindow(r);
            bool isTrans = isWin || IsTransparentRenderer(r);
            jobs.Add(new BakeJob {
                Mesh = mesh,
                HierarchyPath = GetHierarchyPath(r.transform, model.transform),
                AssetPath = AssetDatabase.GetAssetPath(mesh),
                IsWindow = isWin,
                IsOccluder = !isTrans,
                VertexCount = vCount,
                TriangleCount = triCount
            });
        }

        string hash16 = ComputeBakeCacheHash(jobs);
        string cacheDir = Path.GetFullPath(Path.Combine(Application.dataPath, "../../../.cache/pv-wgpu/geometry"));
        string cachePath = Path.Combine(cacheDir, $"rs_s2_baked_{hash16}.bin");

        bool loadedFromCache = TryLoadBakeCache(cachePath, jobs);
        int occluderTris = 0;
        int windowCount = 0;
        int windowBoundaryEdges = 0;

        if (!loadedFromCache)
        {
            var rawTris = new List<BvhTri>(ExpectedTriangles);
            var chunks = new List<WorkChunk>(totalVerts / AoChunkSize + jobs.Count);

            for (int j = 0; j < jobs.Count; j++)
            {
                var job = jobs[j];
                var mesh = job.Mesh;
                var r = ordered[j];

                job.LocalVertices = mesh.vertices;
                job.LocalNormals = mesh.normals;
                job.Uvs = mesh.uv;
                var flatIndices = new List<int>(job.TriangleCount * 3);
                for (int s = 0; s < mesh.subMeshCount; s++)
                {
                    var sub = mesh.GetTriangles(s);
                    flatIndices.AddRange(sub);
                }
                job.Indices = flatIndices.ToArray();

                Matrix4x4 toCar = modelWorldToLocal * r.transform.localToWorldMatrix;
                float det = toCar.determinant;
                Matrix4x4 normalMat = Math.Abs(det) > 1e-8f ? toCar.inverse.transpose : Matrix4x4.identity;
                bool hasNormals = job.LocalNormals != null && job.LocalNormals.Length == job.VertexCount;

                var carVerts = new Vector3[job.VertexCount];
                var carNorms = new Vector3[job.VertexCount];
                for (int v = 0; v < job.VertexCount; v++)
                {
                    carVerts[v] = toCar.MultiplyPoint3x4(job.LocalVertices[v]);
                    Vector3 cn = hasNormals ? normalMat.MultiplyVector(job.LocalNormals[v]) : Vector3.up;
                    carNorms[v] = cn.sqrMagnitude > 1e-12f && IsFinite(cn) ? cn.normalized : Vector3.up;
                }
                job.CarVertices = carVerts;
                job.CarNormals = carNorms;
                job.Colors = new Color32[job.VertexCount];

                if (job.IsWindow)
                {
                    job.WindowBoundary = ExtractWindowBoundary(carVerts, job.Indices);
                    windowCount++;
                    windowBoundaryEdges += job.WindowBoundary.Length;
                }
                else
                {
                    job.WindowBoundary = Array.Empty<EdgeSeg>();
                }

                if (job.IsOccluder)
                {
                    var idx = job.Indices;
                    for (int i = 0; i < idx.Length; i += 3)
                    {
                        Vector3 v0 = carVerts[idx[i]];
                        Vector3 v1 = carVerts[idx[i + 1]];
                        Vector3 v2 = carVerts[idx[i + 2]];
                        if (!IsFinite(v0) || !IsFinite(v1) || !IsFinite(v2)) continue;
                        Vector3 e1 = v1 - v0;
                        Vector3 e2 = v2 - v0;
                        if (Vector3.Cross(e1, e2).sqrMagnitude < 1e-12f) continue;

                        float minX = Math.Min(v0.x, Math.Min(v1.x, v2.x));
                        float minY = Math.Min(v0.y, Math.Min(v1.y, v2.y));
                        float minZ = Math.Min(v0.z, Math.Min(v1.z, v2.z));
                        float maxX = Math.Max(v0.x, Math.Max(v1.x, v2.x));
                        float maxY = Math.Max(v0.y, Math.Max(v1.y, v2.y));
                        float maxZ = Math.Max(v0.z, Math.Max(v1.z, v2.z));
                        rawTris.Add(new BvhTri {
                            V0x = v0.x, V0y = v0.y, V0z = v0.z,
                            E1x = e1.x, E1y = e1.y, E1z = e1.z,
                            E2x = e2.x, E2y = e2.y, E2z = e2.z,
                            MinX = minX, MinY = minY, MinZ = minZ,
                            MaxX = maxX, MaxY = maxY, MaxZ = maxZ,
                            Cx = (v0.x + v1.x + v2.x) * (1f / 3f),
                            Cy = (v0.y + v1.y + v2.y) * (1f / 3f),
                            Cz = (v0.z + v1.z + v2.z) * (1f / 3f)
                        });
                    }
                }

                for (int start = 0; start < job.VertexCount; start += AoChunkSize)
                {
                    int end = Math.Min(start + AoChunkSize, job.VertexCount);
                    chunks.Add(new WorkChunk(j, start, end));
                }
            }

            occluderTris = rawTris.Count;
            BuildBvh(rawTris, out var bvhNodes, out var bvhTris);
            Vector3[] samples = BuildHemisphereSamples(AoRayCount);
            float invRayCount = 1f / AoRayCount;
            float invMaxDistSq = 1f / (AoMaxDist * AoMaxDist);

            var parallelOpts = new ParallelOptions {
                MaxDegreeOfParallelism = Math.Max(1, Environment.ProcessorCount)
            };

            Parallel.For(0, jobs.Count, parallelOpts, j =>
            {
                jobs[j].Tangents = ComputeTangents(jobs[j]);
            });

            Parallel.For<int[]>(
                0,
                chunks.Count,
                parallelOpts,
                () => new int[128],
                (chunkIdx, _, stack) =>
                {
                    var chunk = chunks[chunkIdx];
                    var job = jobs[chunk.JobIndex];
                    var pos = job.CarVertices;
                    var norm = job.CarNormals;
                    var colors = job.Colors;
                    bool isWin = job.IsWindow;
                    var boundary = job.WindowBoundary;

                    for (int v = chunk.Start; v < chunk.End; v++)
                    {
                        Vector3 p = pos[v];
                        Vector3 n = norm[v];
                        float ox = p.x + n.x * AoOriginOffset;
                        float oy = p.y + n.y * AoOriginOffset;
                        float oz = p.z + n.z * AoOriginOffset;

                        // Orthonormal tangent basis around n.
                        float rx = Math.Abs(n.z) < 0.999f ? 0f : 1f;
                        float rz = Math.Abs(n.z) < 0.999f ? 1f : 0f;
                        // tx = normalize(cross(refAxis, n))
                        float txx = -rz * n.y;
                        float txy = rz * n.x - rx * n.z;
                        float txz = rx * n.y;
                        float txLen = (float)Math.Sqrt(txx * txx + txy * txy + txz * txz);
                        float invTx = txLen > 1e-12f ? 1f / txLen : 1f;
                        txx *= invTx; txy *= invTx; txz *= invTx;
                        // ty = cross(n, tx)
                        float tyx = n.y * txz - n.z * txy;
                        float tyy = n.z * txx - n.x * txz;
                        float tyz = n.x * txy - n.y * txx;

                        float occ = 0f;
                        float skyTotal = 0f;
                        float skyOpen = 0f;

                        for (int s = 0; s < AoRayCount; s++)
                        {
                            Vector3 sd = samples[s];
                            float dx = txx * sd.x + tyx * sd.y + n.x * sd.z;
                            float dy = txy * sd.x + tyy * sd.y + n.y * sd.z;
                            float dz = txz * sd.x + tyz * sd.y + n.z * sd.z;

                            float t = TraceBvh(bvhNodes, bvhTris, ox, oy, oz, dx, dy, dz, AoMaxDist, stack);
                            float hitWeight = t < AoMaxDist ? 1f - (t * t) * invMaxDistSq : 0f;
                            occ += hitWeight;
                            if (dy > 0.05f)
                            {
                                skyTotal += 1f;
                                skyOpen += 1f - hitWeight;
                            }
                        }

                        float ao = ClampF(1f - occ * invRayCount, 0.04f, 1f);
                        float skyVis = skyTotal > 0f ? ClampF(skyOpen / skyTotal, 0f, 1f) : 0f;
                        byte edgeByte = 255;
                        if (isWin && boundary.Length > 0)
                        {
                            float dist = ComputeBoundaryDistance(p, boundary);
                            edgeByte = ToByte01(dist / WindowEdgeRange);
                        }

                        colors[v] = new Color32(ToByte01(ao), ToByte01(skyVis), edgeByte, BakedAlphaMagic);
                    }
                    return stack;
                },
                _ => { });

            SaveBakeCache(cachePath, jobs);
        }

        AssetDatabase.StartAssetEditing();
        try
        {
            for (int i = 0; i < jobs.Count; i++)
            {
                var job = jobs[i];
                var mesh = job.Mesh;
                mesh.tangents = job.Tangents;
                mesh.colors32 = job.Colors;
                EditorUtility.SetDirty(mesh);
            }
        }
        finally { AssetDatabase.StopAssetEditing(); }

        // Post-bake contract verification.
        for (int i = 0; i < jobs.Count; i++)
        {
            var job = jobs[i];
            var mesh = job.Mesh;
            var tangents = job.Tangents;
            var colors = job.Colors;
            if (tangents.Length != mesh.vertexCount || colors.Length != mesh.vertexCount)
                throw new InvalidDataException($"Baked attribute count mismatch on {mesh.name}");
            for (int v = 0; v < colors.Length; v++)
            {
                if (colors[v].a != BakedAlphaMagic)
                    throw new InvalidDataException($"Baked alpha magic mismatch on {mesh.name}");
                if (!job.IsWindow && colors[v].b != 255)
                    throw new InvalidDataException($"Non-window boundary channel must be 255 on {mesh.name}");
                var tan = tangents[v];
                if (!IsFinite(tan.x) || !IsFinite(tan.y) || !IsFinite(tan.z) || !IsFinite(tan.w))
                    throw new InvalidDataException($"Non-finite tangent on {mesh.name}");
            }
        }

        sw.Stop();
        if (loadedFromCache)
        {
            Debug.Log($"[RS] Loaded cached AO & tangents ({jobs.Count} meshes, {totalVerts} verts, {sw.Elapsed.TotalSeconds:F2}s) <- {Path.GetFileName(cachePath)}");
        }
        else
        {
            Debug.Log($"[RS] Baked AO & tangents ({jobs.Count} meshes, {totalVerts} verts, {occluderTris} occluder tris, {windowCount} windows/{windowBoundaryEdges} boundary edges, {Environment.ProcessorCount} threads, {sw.Elapsed.TotalSeconds:F2}s) -> {Path.GetFileName(cachePath)}");
        }
    }

    static bool IsWindow(MeshRenderer r)
    {
        var mats = r.sharedMaterials;
        return mats.Length == 1 && mats[0] &&
            (mats[0].name == "Glass_Laminated" || mats[0].name == "Glass_Side");
    }

    static bool IsTransparentRenderer(MeshRenderer r)
    {
        var mats = r.sharedMaterials;
        return mats.Length > 0 && mats.Any(m => m && m.renderQueue >= 3000);
    }

    static Transform FindDomainRoot(Transform t, Transform modelRoot, HashSet<Transform> pivotSet)
    {
        while (t != modelRoot && !pivotSet.Contains(t))
            t = t.parent;
        return t;
    }

    static Bounds TransformBounds(Matrix4x4 matrix, Bounds localBounds)
    {
        Vector3 c = localBounds.center;
        Vector3 e = localBounds.extents;
        var result = new Bounds(matrix.MultiplyPoint3x4(c + new Vector3(-e.x, -e.y, -e.z)), Vector3.zero);
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(e.x, -e.y, -e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(-e.x, e.y, -e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(e.x, e.y, -e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(-e.x, -e.y, e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(e.x, -e.y, e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(-e.x, e.y, e.z)));
        result.Encapsulate(matrix.MultiplyPoint3x4(c + new Vector3(e.x, e.y, e.z)));
        return result;
    }

    static void Classify(Transform domainRoot, Material mat, Bounds carBounds, out int layer, out bool castShadows)
    {
        float diag = carBounds.size.magnitude;
        bool inCabinVolume = mat.name.StartsWith("Cabin_",StringComparison.Ordinal) && diag<.42f;
        if(domainRoot.name=="SpeedNeedle" || inCabinVolume)
        {
            layer = InteriorDetailLayer;
            castShadows = false;
            return;
        }
        layer = 0;
        castShadows = !(NoShadowExteriorMaterials.Contains(mat.name) ||
            (mat.name == "Decal_Black" && diag < 0.25f));
    }

    static int CountTriangles(MeshRenderer[] renderers)
    {
        int total = 0;
        foreach (var r in renderers)
        {
            var mf = r.GetComponent<MeshFilter>();
            var mesh = mf ? mf.sharedMesh : null;
            if (!mesh) throw new InvalidDataException("Missing mesh on renderer " + r.name);
            for (int s = 0; s < mesh.subMeshCount; s++)
                total += (int)mesh.GetIndexCount(s) / 3;
        }
        return total;
    }

    static void BatchByRigidDomain(GameObject model, MeshRenderer[] parts, HashSet<Transform> pivotSet)
    {
        if (!AssetDatabase.IsValidFolder(CombinedFolder))
            AssetDatabase.CreateFolder(Input + "Meshes", "Combined");

        var buckets = new List<BatchBucket>();
        var bucketMap = new Dictionary<BatchKey, BatchBucket>();
        var meshCaches = new Dictionary<Mesh, MeshCache>();
        Matrix4x4 modelWorldToLocal = model.transform.worldToLocalMatrix;

        foreach (var r in parts)
        {
            if (IsWindow(r) || IsTransparentRenderer(r)) continue;
            var mf = r.GetComponent<MeshFilter>();
            var mesh = mf ? mf.sharedMesh : null;
            if (!mesh) throw new InvalidDataException("Missing mesh on renderer " + r.name);
            var mats = r.sharedMaterials;
            if (mesh.subMeshCount != mats.Length)
                throw new InvalidDataException($"Submesh/material mismatch on {r.name}: {mesh.subMeshCount} vs {mats.Length}");

            Transform domainRoot = FindDomainRoot(r.transform, model.transform, pivotSet);
            Bounds carBounds = TransformBounds(modelWorldToLocal * r.transform.localToWorldMatrix, mesh.bounds);

            for (int s = 0; s < mesh.subMeshCount; s++)
            {
                var mat = mats[s];
                Classify(domainRoot, mat, carBounds, out int layer, out bool castShadows);
                var key = new BatchKey(domainRoot, mat, layer, castShadows);
                if (!bucketMap.TryGetValue(key, out var bucket))
                {
                    bucket = new BatchBucket { Key = key };
                    bucketMap.Add(key, bucket);
                    buckets.Add(bucket);
                }
                bucket.Entries.Add(new BatchEntry {
                    Renderer = r,
                    Mesh = mesh,
                    SubMeshIndex = s
                });
            }
        }

        buckets.Sort((a, b) =>
        {
            int cmp = string.CompareOrdinal(a.Key.DomainRoot.name, b.Key.DomainRoot.name);
            if (cmp != 0) return cmp;
            cmp = string.CompareOrdinal(a.Key.Material.name, b.Key.Material.name);
            if (cmp != 0) return cmp;
            cmp = a.Key.Layer.CompareTo(b.Key.Layer);
            if (cmp != 0) return cmp;
            return a.Key.CastShadows.CompareTo(b.Key.CastShadows);
        });

        var consumed = new HashSet<MeshRenderer>();
        var activeCombinedPaths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var outVerts = new List<Vector3>();
        var outNormals = new List<Vector3>();
        var outUvs = new List<Vector2>();
        var outIndices = new List<int>();
        int combinedIndex = 0;

        AssetDatabase.StartAssetEditing();
        try
        {
            foreach (var bucket in buckets)
            {
                var key = bucket.Key;
                if (bucket.Entries.Count == 1 &&
                    bucket.Entries[0].Renderer.sharedMaterials.Length == 1 &&
                    bucket.Entries[0].Mesh.subMeshCount == 1)
                {
                    var single = bucket.Entries[0].Renderer;
                    single.gameObject.layer = key.Layer;
                    single.shadowCastingMode = key.CastShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
                    single.receiveShadows = true;
                    continue;
                }

                outVerts.Clear();
                outNormals.Clear();
                outUvs.Clear();
                outIndices.Clear();

                foreach (var entry in bucket.Entries)
                {
                    consumed.Add(entry.Renderer);
                    var srcMesh = entry.Mesh;
                    var indices = srcMesh.GetTriangles(entry.SubMeshIndex);
                    if (indices.Length == 0) continue;
                    if (indices.Length % 3 != 0)
                        throw new InvalidDataException($"Invalid triangle index count on {entry.Renderer.name}");

                    if (!meshCaches.TryGetValue(srcMesh, out var cache))
                    {
                        cache = new MeshCache {
                            Vertices = srcMesh.vertices,
                            Normals = srcMesh.normals,
                            Uvs = srcMesh.uv
                        };
                        meshCaches.Add(srcMesh, cache);
                    }

                    bool hasNormals = cache.Normals != null && cache.Normals.Length == cache.Vertices.Length;
                    bool hasUvs = cache.Uvs != null && cache.Uvs.Length == cache.Vertices.Length;
                    Matrix4x4 toDomain = key.DomainRoot.worldToLocalMatrix * entry.Renderer.transform.localToWorldMatrix;
                    float det = toDomain.determinant;
                    Matrix4x4 normalMat = Mathf.Abs(det) > 1e-8f ? toDomain.inverse.transpose : Matrix4x4.identity;
                    bool flipWinding = det < 0f;

                    var remap = new int[cache.Vertices.Length];
                    for (int i = 0; i < remap.Length; i++) remap[i] = -1;

                    for (int i = 0; i < indices.Length; i += 3)
                    {
                        int i0 = indices[i];
                        int i1 = flipWinding ? indices[i + 2] : indices[i + 1];
                        int i2 = flipWinding ? indices[i + 1] : indices[i + 2];

                        for (int k = 0; k < 3; k++)
                        {
                            int oldIdx = k == 0 ? i0 : (k == 1 ? i1 : i2);
                            if ((uint)oldIdx >= (uint)cache.Vertices.Length)
                                throw new InvalidDataException($"Vertex index out of range on {entry.Renderer.name}");
                            int newIdx = remap[oldIdx];
                            if (newIdx < 0)
                            {
                                newIdx = outVerts.Count;
                                remap[oldIdx] = newIdx;
                                outVerts.Add(toDomain.MultiplyPoint3x4(cache.Vertices[oldIdx]));
                                Vector3 n = hasNormals ? normalMat.MultiplyVector(cache.Normals[oldIdx]) : Vector3.up;
                                outNormals.Add(n.sqrMagnitude > 1e-12f ? n.normalized : Vector3.up);
                                outUvs.Add(hasUvs ? cache.Uvs[oldIdx] : Vector2.zero);
                            }
                            outIndices.Add(newIdx);
                        }
                    }
                }

                if (outIndices.Count == 0) continue;

                string assetPath = $"{CombinedFolder}/RSC_{combinedIndex:000}.asset";
                combinedIndex++;
                activeCombinedPaths.Add(assetPath);

                var combinedMesh = AssetDatabase.LoadAssetAtPath<Mesh>(assetPath);
                bool createAsset = !combinedMesh;
                if (createAsset) combinedMesh = new Mesh();
                else combinedMesh.Clear(false);

                string nodeName = $"RSC_{key.DomainRoot.name}_{key.Material.name}";
                combinedMesh.name = nodeName;
                combinedMesh.indexFormat = outVerts.Count >= 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16;
                combinedMesh.SetVertices(outVerts);
                combinedMesh.SetNormals(outNormals);
                combinedMesh.SetUVs(0, outUvs);
                combinedMesh.SetTriangles(outIndices, 0, false);
                combinedMesh.RecalculateBounds();

                if (createAsset) AssetDatabase.CreateAsset(combinedMesh, assetPath);
                else EditorUtility.SetDirty(combinedMesh);

                var go = new GameObject(nodeName);
                go.layer = key.Layer;
                go.transform.SetParent(key.DomainRoot, false);
                go.transform.localPosition = Vector3.zero;
                go.transform.localRotation = Quaternion.identity;
                go.transform.localScale = Vector3.one;
                go.AddComponent<MeshFilter>().sharedMesh = combinedMesh;
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterial = key.Material;
                renderer.shadowCastingMode = key.CastShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
                renderer.receiveShadows = true;
            }
        }
        finally { AssetDatabase.StopAssetEditing(); }

        foreach (var r in consumed)
        {
            var mf = r.GetComponent<MeshFilter>();
            UnityEngine.Object.DestroyImmediate(r);
            if (mf) UnityEngine.Object.DestroyImmediate(mf);
        }

        EnsureUniqueMeshes(model, activeCombinedPaths);

        foreach (string guid in AssetDatabase.FindAssets("t:Mesh", new[] { CombinedFolder }))
        {
            string assetPath = AssetDatabase.GUIDToAssetPath(guid);
            if (!activeCombinedPaths.Contains(assetPath))
                AssetDatabase.DeleteAsset(assetPath);
        }

        bool removed;
        do
        {
            removed = false;
            foreach (var t in model.GetComponentsInChildren<Transform>(true))
            {
                if (!t || t == model.transform || pivotSet.Contains(t)) continue;
                if (t.childCount == 0 && t.GetComponents<Component>().Length == 1)
                {
                    UnityEngine.Object.DestroyImmediate(t.gameObject);
                    removed = true;
                }
            }
        } while (removed);
    }
    [MenuItem("Car/Bake PV fleet")]
    public static void Bake()
    {
        if(!AssetDatabase.IsValidFolder(Output)) AssetDatabase.CreateFolder("Assets/Resources","PV");
        BakeOne("Pickup02",493695,56);
        BakeOne("Cleaner10",567672,76);
        BakeOne("Observer07",157738,32);
    }

    static void BakeOne(string key,int expected,int materialCount)
    {
        Input="Assets/PVInput/"+key+"/";
        var finishes=PVMaterials.Bake(key);
        var model=RSGeometry.Create(key,name=>finishes[name]);
        try
        {
            var parts=model.GetComponentsInChildren<MeshRenderer>(true);
            var nodes=model.GetComponentsInChildren<Transform>(true);
            var pivotSet=new HashSet<Transform>(nodes.Where(t=>t!=model.transform && !t.GetComponent<MeshRenderer>()));
            string[] required=key=="Pickup02"? new[]{"Door_FL","Door_FR","Door_RL","Door_RR","Tailgate","SpeedNeedle","SteeringWheel"}:
               key=="Cleaner10"?new[]{"Door_FL","Door_FR","PV10_Brush_Roll","PV10_Wrist","PV10_Telescope","PV10_Lift_Barrel","SteeringWheel","SpeedNeedle"}:
               new[]{"CameraPan","CameraTilt","OpticalAxis_Thermal","OpticalAxis_RGB"};
            foreach(var pivot in required.Concat(new[]{"Wheel_FL","Wheel_FR","Wheel_RL","Wheel_RR"}))
                if(!pivotSet.Any(t=>t.name==pivot)) throw new InvalidDataException("Missing pivot: "+pivot);
            if(CountTriangles(parts)!=expected || finishes.Count!=materialCount)throw new InvalidDataException("Geometry mismatch: "+key);
            var snapshots=pivotSet.ToDictionary(t=>t.name,t=>t.localToWorldMatrix);
            BatchByRigidDomain(model,parts,pivotSet);
            foreach(var t in pivotSet)
                if(!t || t.localToWorldMatrix!=snapshots[t.name])throw new InvalidDataException("Rigid joint changed");
            var finalRenderers=model.GetComponentsInChildren<MeshRenderer>(true);
            if(CountTriangles(finalRenderers)!=expected || finalRenderers.SelectMany(x=>x.sharedMaterials).Any(m=>!m || !m.shader || ShaderUtil.ShaderHasError(m.shader)))
                throw new InvalidDataException("Invalid baked mesh or shader: "+key);
            BakeVertexAttributes(model,finalRenderers);
            AssetDatabase.SaveAssets();
            if(!PrefabUtility.SaveAsPrefabAsset(model,Output+"/"+key+".prefab")) throw new IOException("Prefab not saved "+key);
            AssetDatabase.SaveAssets();
            Debug.Log($"[PV] PASS {key}: {expected} triangles, {finishes.Count} finishes, {finalRenderers.Length} draws, {pivotSet.Count} joints");
        }
        finally { UnityEngine.Object.DestroyImmediate(model); }
    }
}
