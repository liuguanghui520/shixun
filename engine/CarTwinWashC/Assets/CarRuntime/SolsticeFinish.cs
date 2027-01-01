using System;
using System.IO;
using UnityEngine;

namespace CarTwin.Runtime
{
    // SFT1 stores a little-endian 16 byte header followed by linear RGBA8,
    // slice-major and then largest to smallest mip. No browser image decoder.
    internal sealed class SolsticeFinish : IDisposable
    {
        const int Side=640, Layers=8;
        static readonly int Slot=Shader.PropertyToID("_SolsticeFinish");
        static readonly int Ready=Shader.PropertyToID("_SolsticeFinishReady");
        Texture2DArray atlas;
        bool disposed;

        public SolsticeFinish()
        {
            Shader.SetGlobalFloat(Ready,0f);
            if (!SystemInfo.supports2DArrayTextures) return;
            TextAsset asset=null;
            try
            {
                asset=Resources.Load<TextAsset>("Works/SolsticeFinish");
                if (!asset) throw new FileNotFoundException("Missing Works/SolsticeFinish");
                byte[] data=asset.bytes;
                int offset=16, total=offset;
                for (int s=Side;s>0;s>>=1) total+=s*s*4*Layers;
                if (data.Length!=total || BitConverter.ToUInt32(data,0)!=0x31544653u ||
                    BitConverter.ToInt32(data,4)!=Side || BitConverter.ToInt32(data,8)!=Side ||
                    BitConverter.ToInt32(data,12)!=Layers)
                    throw new InvalidDataException("SFT1 header or length mismatch");

                atlas=new Texture2DArray(Side,Side,Layers,TextureFormat.RGBA32,true,true)
                {
                    name="Solstice | industrial microstructure",
                    filterMode=FilterMode.Trilinear,
                    anisoLevel=2,
                    wrapModeU=TextureWrapMode.Repeat, wrapModeV=TextureWrapMode.Repeat,
                    wrapModeW=TextureWrapMode.Clamp
                };
                for (int layer=0;layer<Layers;++layer)
                for (int mip=0;mip<atlas.mipmapCount;++mip)
                {
                    int s=Mathf.Max(1,Side>>mip);
                    atlas.SetPixelData(data,mip,layer,offset);
                    offset+=s*s*4;
                }
                if (offset!=total) throw new InvalidDataException("SFT1 mip count mismatch");
                atlas.Apply(false,true);
                Shader.SetGlobalTexture(Slot,atlas);
                Shader.SetGlobalFloat(Ready,1f);
            }
            catch (Exception e)
            {
                Dispose();
                Debug.LogWarning("[Solstice] Industrial base materials retained: "+e.Message);
            }
            finally
            {
                if (asset) Resources.UnloadAsset(asset);
            }
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed=true;
            Shader.SetGlobalFloat(Ready,0f);
            Shader.SetGlobalTexture(Slot,null);
            if (atlas) UnityEngine.Object.Destroy(atlas);
            atlas=null;
        }
    }
}
