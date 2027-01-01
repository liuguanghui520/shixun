using System.IO;
using UnityEngine;

namespace CarTwin.Runtime
{
    // GLS1 is independent of the flora stream. Only the first map stores sRGB.
    internal sealed class GroveSoil : System.IDisposable
    {
        readonly Texture2D[] layers=new Texture2D[3];

        public GroveSoil(Material road)
        {
            road.SetFloat("_SoilReady",0f);
            var source=Resources.Load<TextAsset>("Autumn/Soil");
            if(!source)
            {
                Debug.LogWarning("[Grove] Soil pack unavailable, using procedural ground.");
                return;
            }
            try
            {
                using(var input=new BinaryReader(new MemoryStream(source.bytes,false)))
                {
                    if(input.ReadUInt32()!=0x31534c47u) throw new InvalidDataException("Unknown soil data");
                    for(int i=0;i<layers.Length;i++)
                    {
                        int size=input.ReadInt32(), side=i==2?512:1024;
                        if(size<64 || size>5*1024*1024 || size>input.BaseStream.Length-input.BaseStream.Position)
                            throw new InvalidDataException("Soil layer length");
                        var tex=layers[i]=new Texture2D(2,2,TextureFormat.RGBA32,true,i!=0);
                        if(!tex.LoadImage(input.ReadBytes(size),true) || tex.width!=side || tex.height!=side)
                            throw new InvalidDataException("Soil layer decode");
                        tex.name=i==0?"Litter albedo + height":i==1?"Litter slope + roughness + coverage":"Loam relief + moss";
                        tex.wrapMode=TextureWrapMode.Repeat;
                        tex.filterMode=FilterMode.Trilinear;
                        tex.anisoLevel=4;
                    }
                    if(input.BaseStream.Position!=input.BaseStream.Length)
                        throw new InvalidDataException("Unexpected soil trailer");
                }
                road.SetTexture("_LitterColour",layers[0]);
                road.SetTexture("_LitterRelief",layers[1]);
                road.SetTexture("_LoamBed",layers[2]);
                road.SetFloat("_SoilReady",1f);
            }
            catch(System.Exception ex)
            {
                Dispose();
                Debug.LogWarning("[Grove] Procedural ground fallback. "+ex.Message);
            }
            finally { Resources.UnloadAsset(source); }
        }

        public void Dispose()
        {
            for(int i=0;i<layers.Length;i++)
            {
                if(layers[i]) Object.Destroy(layers[i]);
                layers[i]=null;
            }
        }
    }
}
