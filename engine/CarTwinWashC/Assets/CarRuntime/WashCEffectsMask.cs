using System;

namespace CarTwin.Runtime
{
    // Single-glass state, 10 mm / texel. Each texel votes with the area of
    // its intersection with the 16 real mirror faces, not a nominal 30 m².
    // No Unity dependency so the exact accumulator can be tested off line.
    internal sealed class WashCEffectsMask
    {
        internal const int W=600,H=500,Dry=128;
        internal const double DrySeconds=18.0;
        const double Cell=.01,HalfLength=1.6;
        // Segment count three per 90 degree corner, top bevel inset .8 mm.
        const double CornerLoss=.25*.0037*.0037;
        internal readonly byte[] Pixels=new byte[W*H];
        readonly double[] width=new double[W],height=new double[H];
        internal readonly double Total;
        internal double Clean { get; private set; }
        internal float Progress => count==W*H ? 1f : (float)Math.Min(.999999,Clean/Total);
        int count;
        internal int Wet { get; private set; }
        bool last;
        double previousU,previousV,previousX,previousY,previousD,age;
        internal WashCEffectsMask()
        {
            double a=Sizes(width,W/4),b=Sizes(height,H/4);
            Total=a*b-64*CornerLoss;
        }
        static double Sizes(double[] cells,int pane)
        {
            double length=0;
            for(int i=0;i<cells.Length;i++)
            {
                bool outer=i==0 || i==cells.Length-1;
                cells[i]=Cell-(outer?.0008:i%pane==0 || i%pane==pane-1?.0048:0);
                length+=cells[i];
            }
            return length;
        }
        internal void Clear()
        {
            Array.Clear(Pixels,0,Pixels.Length);
            count=Wet=0;Clean=age=0;last=false;
        }
        // 0 untouched, 128 dry glass, 129..255 decreasing film thickness.
        // Evaporation consumes session time even after releasing the roller.
        bool Evaporate(double dt)
        {
            if(Wet==0){age=0;return false;}
            age+=Math.Min(120,Math.Max(0,dt))*(255-Dry)/DrySeconds;
            if(age<1)return false;
            int n=(int)age;age-=n;
            for(int i=0;i<Pixels.Length;i++)
            {
                if(Pixels[i]<=Dry)continue;
                int value=Math.Max(Dry,Pixels[i]-n);
                Pixels[i]=(byte)value;
                if(value==Dry)Wet--;
            }
            return true;
        }
        // u,v are actual measured axis midpoints; x,y are its in-plane unit
        // direction. Contact is a chord of the R=.500 m compliant envelope.
        // Gaps, releases and discontinuities never interpolate a wash trail.
        internal bool Tick(double dt,bool touching,bool paused,bool spray,
            double u,double v,double x,double y,double distance,double tilt)
        {
            if(paused)return false;
            bool changed=Evaporate(dt);
            double norm=x*x+y*y;
            if(!(touching && Math.Abs(distance-.496)<=.00151 && Math.Abs(tilt)<.00051 &&
                Math.Abs(x)>.99998 && norm<1.001 && Math.Abs(u)<3.1 && Math.Abs(v)<2.7))
            {last=false;return changed;}
            if(x<0){x=-x;y=-y;}
            double scale=1/Math.Sqrt(norm);
            x*=scale;y*=scale;
            double du=u-previousU,dv=v-previousV;
            int n=last && Math.Abs(du)<.03 && Math.Abs(dv)<.65 ?
                Math.Max(1,(int)Math.Ceiling(Math.Abs(dv)/.036)) : 1;
            for(int j=n-1;j>=0;j--)
            {
                double k=j/(double)n;
                changed|=Stamp(u-k*du,v-k*dv,x+k*(previousX-x),y+k*(previousY-y),
                    distance+k*(previousD-distance),spray);
            }
            previousU=u;previousV=v;previousX=x;previousY=y;previousD=distance;last=true;
            return changed;
        }
        bool Stamp(double u,double v,double x,double y,double d,bool spray)
        {
            double chord=Math.Sqrt(.25-d*d);
            double span=chord+Math.Abs(y)*HalfLength;
            int x0=Math.Max(0,(int)Math.Floor((u+3-1.601)*100));
            int x1=Math.Min(W-1,(int)Math.Floor((u+3+1.601)*100));
            int y0=Math.Max(0,(int)Math.Floor((v+2.5-span)*100));
            int y1=Math.Min(H-1,(int)Math.Floor((v+2.5+span)*100));
            bool changed=false;
            for(int j=y0;j<=y1;j++)
            {
                double b=(j+.5)*Cell-2.5-v;
                for(int i=x0,p=j*W+x0;i<=x1;i++,p++)
                {
                    double a=(i+.5)*Cell-3-u;
                    if(Math.Abs(a*x+b*y)>HalfLength || Math.Abs(b*x-a*y)>chord)continue;
                    int old=Pixels[p];
                    if(old==255 || (!spray && old!=0))continue;
                    if(old==0)
                    {
                        double area=width[i]*height[j];
                        if(height[j]<Cell && width[i]<Cell)area-=CornerLoss;
                        Clean+=area;count++;
                    }
                    if(spray && old<=Dry)Wet++;
                    Pixels[p]=spray?(byte)255:(byte)Dry;
                    changed=true;
                }
            }
            return changed;
        }
    }
}
