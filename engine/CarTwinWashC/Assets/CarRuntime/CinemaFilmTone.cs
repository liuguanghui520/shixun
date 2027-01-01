using System;
using UnityEngine;

namespace CarTwin.Runtime
{
    // The URP 14 LDR grading path feeds its optional user LUT with
    // sRGB(Neutral(HDR * exp2(postExposure))). Use Neutral as the shaper
    // for a *single* display transform, leaving the internal LUT neutral.
    // No image statistics, history, per-shot white balance or frame updates.
    internal static class CinemaFilmTone
    {
        // Neutral reaches white at 5.3 / 1.31338. Threefold headroom gives
        // about 12.1 times unit white including the user's +/-1 EV adjustment.
        public const float ShaperEV = -1.5849625f;

        static double Neutral(double x)
        {
            return (x*(.2*x+.0696)+.00544)/(x*(.2*x+.29)+.0816)-1.0/15;
        }

        static double Decode(double code)
        {
            double goal=code<=.04045 ? code/12.92 : Math.Pow((code+.055)/1.055,2.4);
            double white=Neutral(5.3);
            double lo=0, hi=5.3;
            // Only evaluated once per axis sample, including both endpoints.
            for (int i=0;i<32;++i)
            {
                double x=(lo+hi)*.5;
                if (Neutral(x)<goal*white) lo=x;
                else hi=x;
            }
            return code==0 ? 0 : (lo+hi)*1.5*white;
        }

        static double Curve(double x) => x*(1.030*x+.042)/(x*(x+.405)+.24);

        static double Smooth(double a,double b,double x)
        {
            double u=Math.Min(1,Math.Max(0,(x-a)/(b-a)));
            return u*u*(3-2*u);
        }

        static float Encode(double x)
        {
            x=Math.Min(1,Math.Max(0,x));
            return (float)(x<=.0031308 ? x*12.92 : 1.055*Math.Pow(x,1/2.4)-.055);
        }

        // Work in the code domain before the 32-cube is quantized. The middle
        // range is steepened gently, keeping both the toe and shoulder intact.
        // Bend the violet component towards steel without warming neutral paint.
        static Color Gold(double r,double g,double b)
        {
            // All gates are permutation symmetric. Opponent terms then cancel
            // on the neutral axis even through trilinear LUT interpolation.
            double y=(r+g+b)/3;
            double range=Smooth(.035,.23,y)*(1-Smooth(.62,.835,y));
            double low=Math.Min(r,Math.Min(g,b));
            double width=Math.Max(r,Math.Max(g,b))-low;
            double preserve=(1-Smooth(.095,.32,width))*Smooth(.03,.22,r)*Smooth(.03,.22,g)*Smooth(.03,.22,b);
            double contrast=.086*(y-.40)*range*preserve;
            double gap=.5*(r+b)-g;
            double light=Smooth(.18,.52,y);
            double split=(.32*light-.17)*(r-b);
            double dr=(split-.58*gap)*range*preserve;
            double db=(-.9*split-.09*gap)*range*preserve;
            double dg=-(.2126*dr+.0722*db)/.7152;
            return new Color((float)Math.Min(1,Math.Max(0,r+contrast+dr)),
                             (float)Math.Min(1,Math.Max(0,g+contrast+dg)),
                             (float)Math.Min(1,Math.Max(0,b+contrast+db)),1);
        }

        internal static Color Map(double r,double g,double b,double u,double v,double w,bool split=false)
        {
            double peak=Math.Max(r,Math.Max(g,b));
            if (peak<=0) return new Color(0,0,0,1);
            // Measure the transition in the LUT's own coordinate system, so
            // the shoulder doesn't cross a whole hue transition in one cell.
            double high=Math.Max(u,Math.Max(v,w));
            double chroma=1-Math.Min(u,Math.Min(v,w))/high;
            // Compress near-whites smoothly across channels while preserving
            // more of the original ratios in coloured LEDs and dark trim.
            double ratio=.60*Smooth(.29,.84,chroma)+.28*(1-Smooth(.080,.26,high));
            double slope=Curve(peak)/peak;
            double neutral=.12*Smooth(.32,.59,high)*(1-Smooth(.15,.35,chroma));
            double light=(Curve(r)+Curve(g)+Curve(b))*(neutral/3);
            double weight=(1-neutral)*(1-ratio);
            double gain=(1-neutral)*ratio*slope;
            Color c=new Color(Encode(weight*Curve(r)+gain*r+light),
                             Encode(weight*Curve(g)+gain*g+light),
                             Encode(weight*Curve(b)+gain*b+light),1);
            return split ? Gold(c.r,c.g,c.b) : c;
        }

        public static Color[] Bake(int n,bool split=false)
        {
            double[] points=new double[n];
            for (int i=0;i<n;++i) points[i]=Decode(i/(double)(n-1));
            Color[] pixels=new Color[n*n*n];
            // Unity LUT strip: red varies within each tile, green runs up,
            // blue selects the tile. Sampling uses linear data, no mip chain.
            int p=0;
            double d=1.0/(n-1);
            for (int g=0;g<n;++g)
                for (int b=0;b<n;++b)
                    for (int r=0;r<n;++r)
                        pixels[p++]=Map(points[r],points[g],points[b],r*d,g*d,b*d,split);
            return pixels;
        }
    }
}
