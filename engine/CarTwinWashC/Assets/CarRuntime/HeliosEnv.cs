using System;
using System.IO;
using UnityEngine;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // One array for all station presets. Keep the original GGX mip chains
    // and release the CPU copies immediately after the upload.
    internal sealed class HeliosEnv : IDisposable
    {
        const int Width = 256, Height = 128, Layers = 42;
        static readonly int Slot = Shader.PropertyToID("_HeliosLocalEnv");
        static readonly int Ready = Shader.PropertyToID("_HeliosEnvReady");
        Texture2DArray atlas;

        public HeliosEnv()
        {
            Shader.SetGlobalFloat(Ready, 0f);
            TextAsset asset = Resources.Load<TextAsset>("Works/HeliosEnv");
            try
            {
                if (!asset) throw new FileNotFoundException("Missing Works/HeliosEnv");
                byte[] data = asset.bytes;
                int offset = 16;
                if (data.Length < offset || BitConverter.ToUInt32(data, 0) != 0x31564548u ||
                    BitConverter.ToInt32(data, 4) != Width || BitConverter.ToInt32(data, 8) != Height ||
                    BitConverter.ToInt32(data, 12) != Layers)
                    throw new InvalidDataException("Invalid HEV1 header");
                atlas = new Texture2DArray(Width, Height, Layers, TextureFormat.RGBA32, true, true)
                {
                    name = "Helios | station GGX",
                    filterMode = FilterMode.Trilinear,
                    wrapModeU = TextureWrapMode.Repeat,
                    wrapModeV = TextureWrapMode.Clamp,
                    wrapModeW = TextureWrapMode.Clamp,
                    anisoLevel = 1
                };
                for (int layer = 0; layer < Layers; layer++)
                for (int mip = 0; mip < atlas.mipmapCount; mip++)
                {
                    int bytes = Mathf.Max(1, Width >> mip) * Mathf.Max(1, Height >> mip) * 4;
                    if (offset + bytes > data.Length) throw new EndOfStreamException("Truncated HEV1");
                    atlas.SetPixelData(data, mip, layer, offset);
                    offset += bytes;
                }
                if (offset != data.Length) throw new InvalidDataException("Unexpected HEV1 size");
                atlas.Apply(false, true);
                Shader.SetGlobalTexture(Slot, atlas);
                Shader.SetGlobalFloat(Ready, 1f);
            }
            catch (Exception error)
            {
                if (atlas) Object.Destroy(atlas);
                atlas = null;
                Debug.LogWarning("[Helios] Using analytic reflections. " + error.Message);
            }
            finally
            {
                if (asset) Resources.UnloadAsset(asset);
            }
        }

        public void Dispose()
        {
            if (!atlas) return;
            if (Shader.GetGlobalTexture(Slot) == atlas)
            {
                Shader.SetGlobalFloat(Ready, 0f);
                Shader.SetGlobalTexture(Slot, (Texture)null);
            }
            Object.Destroy(atlas);
            atlas = null;
        }
    }
}
