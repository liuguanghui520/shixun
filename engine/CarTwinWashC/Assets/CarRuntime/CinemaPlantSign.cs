using System;
using System.IO;
using UnityEngine;

namespace CarTwin.Runtime
{
    // The inherited station plaque describes a different generating process.
    // Replace only the contiguous old glyph indices. The original yard stays
    // intact on disk, all LODs keep their original draw and bounds.
    internal sealed class CinemaPlantSign
    {
        readonly int[] sizes = new int[9];
        readonly byte[] vertices;
        readonly int[] indices;

        public CinemaPlantSign()
        {
            var data = Resources.Load<TextAsset>("Works/CinemaPlantSign");
            if (!data) throw new InvalidDataException("Missing switchyard lettering");
            try
            {
                using (var r = new BinaryReader(new MemoryStream(data.bytes)))
                {
                    if (r.ReadUInt32()!=0x31355043u) throw new InvalidDataException("Sign header");
                    int n = r.ReadInt32(), ic = r.ReadInt32();
                    if(n<3 || n>20000 || ic<3 || ic>60000 || ic%3!=0)
                        throw new InvalidDataException("Sign size");
                    for (int j=0; j<sizes.Length; j++) sizes[j]=r.ReadInt32();
                    vertices=r.ReadBytes(n*40);
                    indices=new int[ic];
                    for(int j=0;j<ic;j++)
                    {
                        int v=r.ReadInt32();
                        if(v<0 || v>=n) throw new InvalidDataException("Sign index");
                        indices[j]=v;
                    }
                    if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Sign tail");
                }
            }
            finally { Resources.UnloadAsset(data); }
        }

        public void Patch(BinaryReader r,int lod,ref int n,ref int ic,out byte[] v,out byte[] f)
        {
            int off=lod*3,skip=sizes[off+2];
            if(n!=sizes[off] || ic!=sizes[off+1] || skip<0 || skip>ic || skip%3!=0)
                throw new InvalidDataException("Incompatible switchyard LOD");
            int oldBytes=n*40;
            v=new byte[oldBytes+vertices.Length];
            if(r.Read(v,0,oldBytes)!=oldBytes)throw new EndOfStreamException();
            Buffer.BlockCopy(vertices,0,v,oldBytes,vertices.Length);
            int kept=(ic-skip)*4;
            f=new byte[kept+indices.Length*4];
            r.BaseStream.Position+=skip*4;
            if(r.Read(f,0,kept)!=kept)throw new EndOfStreamException();
            var remapped=new int[indices.Length];
            for(int i=0;i<remapped.Length;i++)remapped[i]=indices[i]+n;
            Buffer.BlockCopy(remapped,0,f,kept,remapped.Length*4);
            n=v.Length/40;
            ic=f.Length/4;
        }
    }
}
