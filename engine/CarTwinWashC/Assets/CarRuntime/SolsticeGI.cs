using System;
using System.IO;
using UnityEngine;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // One uncompressed linear UNorm volume. The same sampler interpolates
    // both premultiplied records. Support addresses use integer Load instead.
    internal sealed class SolsticeGI : IDisposable
    {
        const int Width = 640, Rows = 352, Levels = 16, Offset = 16;
        static readonly int Slot = Shader.PropertyToID("_SolsticeGI");
        static readonly int Enabled = Shader.PropertyToID("_SolsticeGIReady");
        Texture3D volume;

        public SolsticeGI()
        {
            Shader.SetGlobalFloat(Enabled, 0f);
            TextAsset asset = null;
            try
            {
                if (!SystemInfo.supports3DTextures || SystemInfo.maxTexture3DSize < Width)
                    throw new NotSupportedException("640-wide 3D textures unavailable");
                asset = Resources.Load<TextAsset>("Works/SolsticeGI");
                if (!asset) throw new FileNotFoundException("Works/SolsticeGI");
                byte[] raw = asset.bytes;
                if (raw.Length != Offset + Width * Rows * Levels * 4 ||
                    BitConverter.ToUInt32(raw, 0) != 0x31494753u ||
                    BitConverter.ToInt32(raw, 4) != Width ||
                    BitConverter.ToInt32(raw, 8) != Rows ||
                    BitConverter.ToInt32(raw, 12) != Levels)
                    throw new InvalidDataException("Invalid SGI1 volume");
                volume = new Texture3D(Width, Rows, Levels,
                    UnityEngine.Experimental.Rendering.GraphicsFormat.R8G8B8A8_UNorm,
                    UnityEngine.Experimental.Rendering.TextureCreationFlags.None)
                {
                    name = "Solstice | static diffuse transport",
                    wrapMode = TextureWrapMode.Clamp,
                    filterMode = FilterMode.Bilinear,
                    anisoLevel = 1
                };
                volume.SetPixelData(raw, 0, Offset);
                volume.Apply(false, true);
                Shader.SetGlobalTexture(Slot, volume);
                Shader.SetGlobalFloat(Enabled, 1f);
            }
            catch (Exception error)
            {
                if (volume) Object.Destroy(volume);
                volume = null;
                Debug.LogWarning("[Solstice] Falling back to hemispherical fill. " + error.Message);
            }
            finally
            {
                if (asset) Resources.UnloadAsset(asset);
            }
        }

        public void Dispose()
        {
            if (!volume) return;
            if (Shader.GetGlobalTexture(Slot) == volume)
            {
                Shader.SetGlobalFloat(Enabled, 0f);
                Shader.SetGlobalTexture(Slot, (Texture)null);
            }
            Object.Destroy(volume);
            volume = null;
        }
    }
}
