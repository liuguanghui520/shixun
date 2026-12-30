using System;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;

namespace CarTwin.Runtime
{
    [Serializable]
    internal sealed class Telemetry
    {
        public string vehicleId="CAR_002", view="orbit", source="sim";
        public long seq=0;
        public float speed, battery=86, temperature=24;
        public bool headlight=false, leftDoor=false, rightDoor=false, engine=false, night=false, online=true;

        public float TourSpeed => vehicleId=="CAR_001"?8f:vehicleId=="CAR_003"?6f:36f;
        public Telemetry ForTour()
        {
            var preview=(Telemetry)MemberwiseClone();
            preview.source="tour";
            preview.speed=TourSpeed;
            preview.online=true;
            return preview;
        }
    }

    // A tiny bitmap font keeps the telemetry display independent of TMP, browser fonts
    // and the locale of the build machine. The texture is only uploaded on state changes.
    internal sealed class TelemetryBoard
    {
        const int W=312,H=62;
        readonly Color32[] pixels=new Color32[W*H];
        readonly Texture2D map;
        readonly Transform board;
        readonly Dictionary<char,byte[]> glyphs=new Dictionary<char,byte[]>();
        readonly Color32 white=Studio.Rgb(0xf6fbff), cyan=Studio.Rgb(0x51e8ff),
                        muted=Studio.Rgb(0xa0b7cf), green=Studio.Rgb(0x54e9aa), amber=Studio.Rgb(0xffaf53);

        public TelemetryBoard(Camera camera)
        {
            const string alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-+_/.%#";
            string[] font={
                "0e11131519110e","040c040404040e","0e11010204081f","1e01010e01011e","02060a121f0202",
                "1f10101e01011e","0e10101e11110e","1f010204080808","0e11110e11110e","0e11110f01010e",
                "0e11111f111111","1e11111e11111e","0f10101010100f","1e11111111111e","1f10101e10101f",
                "1f10101e101010","0f10101311110e","1111111f111111","0e04040404040e","0702020212120c",
                "11121418141211","1010101010101f","111b1515111111","11191515131111","0e11111111110e",
                "1e11111e101010","0e11111115120d","1e11111e141211","0f10100e01011e","1f040404040404",
                "1111111111110e","11111111110a04","1111111515150a","11110a040a1111","11110a04040404",
                "1f01020408101f","0000001f000000","0004041f040400","0000000000001f","01010204081010",
                "00000000000c0c","19190204081313","0a0a1f0a1f0a0a"
            };
            for(int i=0;i<alphabet.Length;i++)
            {
                var rows = new byte[7];
                for(int y=0;y<7;y++) rows[y]=Convert.ToByte(font[i].Substring(y*2,2),16);
                glyphs.Add(alphabet[i],rows);
            }
            map=new Texture2D(W,H,TextureFormat.RGBA32,false){name="Live telemetry",filterMode=FilterMode.Bilinear,
                wrapMode=TextureWrapMode.Clamp};
            // The panel must keep its contrast independently of the vehicle lighting.
            var m=new Material(Resources.Load<Material>("CarLED")){name="Instrument LEDs"};
            m.SetColor("_BaseColor",Color.white);
            m.SetTexture("_BaseMap",map);
            var g=new Geometry();
            g.Grid(m,1,1,(u,v)=>new Vector3(u-.5f,v-.5f,0),Vector3.back);
            board=g.Bake("Speed display",camera.transform);
            board.gameObject.layer=27; // Exclude the driver HUD from the road probe.
        }

        public void SetVisible(bool value) => board.gameObject.SetActive(value);

        public void Frame(Camera camera,bool cockpit=false)
        {
            float depth=cockpit?.08f:.83f;
            float span=2*depth*Mathf.Tan(camera.fieldOfView*Mathf.Deg2Rad*.5f);
            float height=span*Mathf.Min(.099f,.675f*camera.aspect*H/W);
            board.localPosition=new Vector3(0,span*(camera.aspect<1.18f?.281f:.315f),depth);
            board.localScale=new Vector3(height*W/H,height,1);
        }

        void Rect(int x,int y,int w,int h,Color32 c)
        {
            for(int row=y;row<y+h;row++)
            for(int col=x;col<x+w;col++)
                pixels[(H-1-row)*W+col]=c;
        }

        void Text(string value,int x,int y,int scale,Color32 color)
        {
            foreach(char ch in value)
            {
                if (x+5*scale>W) break;
                if(glyphs.TryGetValue(ch,out var glyph))
                    for(int r=0;r<7;r++)
                    for(int c=0;c<5;c++)
                        if((glyph[r] & (16>>c))!=0) Rect(x+c*scale,y+r*scale,scale,scale,color);
                x+=6*scale;
            }
        }

        public void Show(Telemetry s)
        {
            Rect(0,0,W,H,Studio.Rgb(0x0b1a2c));
            Rect(0,0,4,H,s.online?cyan:amber);
            Rect(186,9,1,44,Studio.Rgb(0x394f65));
            var speed=Mathf.RoundToInt(s.speed).ToString(CultureInfo.InvariantCulture).PadLeft(3);
            Text(speed,11,10,6,s.online?white:muted);
            Text("KM/H",124,12,2,cyan);
            Text(!s.online?"OFF":s.engine?"RUN":"IDLE",124,36,2,!s.online?amber:s.engine?green:muted);
            Text(Mathf.RoundToInt(s.battery)+"%",198,12,2,s.battery<20?amber:green);
            Text(Mathf.RoundToInt(s.temperature)+"C",251,12,2,s.temperature>60?amber:white);
            string source=string.IsNullOrEmpty(s.source)?"---":s.source.ToUpperInvariant();
            if (source.Length>6) source=source.Substring(0,6);
            Text(source+" #"+s.seq.ToString(CultureInfo.InvariantCulture),198,38,1,muted);
            Rect(198,50,101,2,Studio.Rgb(0x263a4c));
            Rect(198,50,Mathf.RoundToInt(s.battery),2,s.battery<20?amber:cyan);
            map.SetPixels32(pixels);
            map.Apply(false,false);
        }
    }
}
