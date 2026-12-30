// CPU rasterizer for helios_shadow.py. No engine/plugin dependency.
// Coordinates are Unity east/up/north, lengths are metres. Both triangle
// windings cast. Project the complete instance before clipping to any strip.
#include <algorithm>
#include <cmath>
#include <vector>
#include <cstdint>
#include <type_traits>
#include <cstdlib>
#include <cstring>

#ifdef _WIN32
#define EXPORT extern "C" __declspec(dllexport)
#else
#define EXPORT extern "C"
#endif

namespace {
struct P { float x,y,z; };
struct Q { float x,z; };
struct I { uint32_t i,j,k; };
P operator+(P a,P b) {return {a.x+b.x,a.y+b.y,a.z+b.z};}
P operator*(P v,float s) {return {v.x*s,v.y*s,v.z*s};}
float dot(P a,P b) {return a.x*b.x+a.y*b.y+a.z*b.z;}
P unit(P a){return a*(1.f/std::sqrt(std::max(1.e-20f,dot(a,a))));}
P cross(P a,P b){return {a.y*b.z-b.y*a.z,a.z*b.x-b.z*a.x,a.x*b.y-a.y*b.x};}

// z is interpolated blocker height along the ray. It is affine because
// this is orthographic and the sun is above the horizon.
template<class T> void draw(T* dst,int w,int h,const std::vector<P>& p,const I* tris,int nt) {
    for(int t=0;t<nt;++t){
        I f=tris[t]; P a=p[f.i], b=p[f.j], c=p[f.k];
        int x0=std::max(0,int(std::ceil(std::min(a.x,std::min(b.x,c.x)))));
        int x1=std::min(w-1,int(std::floor(std::max(a.x,std::max(b.x,c.x)))));
        if(x0>x1)continue;
        int y0=std::max(0,int(std::ceil(std::min(a.y,std::min(b.y,c.y)))));
        int y1=std::min(h-1,int(std::floor(std::max(a.y,std::max(b.y,c.y)))));
        if(y0>y1)continue;
        float bx=b.x-a.x,by=b.y-a.y,cx=c.x-a.x,cy=c.y-a.y;
        float det=bx*cy-cx*by;
        if(std::abs(det)<1.e-9f)continue;
        float inv=1.f/det;
        for(int y=y0;y<=y1;++y){
            float v=y-a.y;
            for(int x=x0;x<=x1;++x){
                float u=x-a.x;
                float s=(u*cy-v*cx)*inv, r=(bx*v-by*u)*inv;
                if(s<-.000001f||r<-.000001f||s+r>1.000001f)continue;
                T& cur=dst[y*w+x];
                if constexpr (std::is_same<T,uint16_t>::value) {
                    int val=int(256.f*(a.z+s*(b.z-a.z)+r*(c.z-a.z))+.5f);
                    if(val>cur)cur=uint16_t(std::min(65535,val));
                } else cur=1;
            }
        }
    }
}
}

EXPORT void hsPlant(uint16_t* depth,int w,int h,float density,const P* xyz,int count,
                    const I* tris,int nt,const P* frame,const P* loc) {
    std::vector<P> p(count);
    for(int i=0;i<count;++i) {
        P q=xyz[i]+*loc;
        p[i]={(128.f+dot(q,frame[0]))*density-.5f,
              (240.f+dot(q,frame[1]))*density-.5f,q.y};
    }
    draw(depth,w,h,p,tris,nt);
}

EXPORT void hsField(uint8_t* output,int n,float extent,int ss,const Q* locations,int count,
                    const P* base,int nb,const I* bi,int nbi,
                    const P* dish,int nd,const I* di,int ndi,const P* light) {
    P sun=*light;
    const float slopeX=sun.x/sun.y, slopeZ=sun.z/sun.y;
    int w=n*ss;
    float k=w/extent;
    constexpr int rows=160;
    std::vector<uint8_t> mask(w*rows*ss);
    std::vector<P> a(nb),b(nd);
    for(int y=0;y<n;y+=rows){
        int h=std::min(rows,n-y)*ss;
        std::fill_n(mask.data(),w*h,uint8_t(0));
        // Slot 0 is H00000. Its entire moving assembly is resolved at draw time.
        for(int j=1;j<count;++j) {
            float x=locations[j].x,z=locations[j].z;
            if(std::abs(x)>extent*.5f+24.f||std::abs(z-(y*ss+h*.5f)/k+extent*.5f)>24.f+.5f*h/k)continue;
            P nrm=unit(sun+unit(P{-x,228.5f,-z}));
            P right=unit(P{-nrm.z,0,nrm.x});
            if(dot(right,right)<.5f) right=P{1,0,0};
            P fore=cross(right,nrm);
            float ox=(x+extent*.5f)*k-.5f,oz=(z+extent*.5f)*k-y*ss-.5f;
            auto project=[&](P p)->P {
                return {ox+(p.x-p.y*slopeX)*k,oz+(p.z-p.y*slopeZ)*k,p.y};
            };
            for(int i=0;i<nb;++i)a[i]=project(base[i]);
            for(int i=0;i<nd;++i){
                P r=dish[i];
                b[i]=project(right*r.x+nrm*(r.y-3.5f)+fore*r.z+P{0,3.5f,0});
            }
            draw(mask.data(),w,h,a,bi,nbi);
            draw(mask.data(),w,h,b,di,ndi);
        }
        for(int i=0;i<h;i+=ss) for(int j=0;j<w;j+=ss) {
            int total=0;
            for(int sy=0;sy<ss;++sy)
                for(int sx=0;sx<ss;++sx)total+=mask[(i+sy)*w+j+sx];
            output[(y+i/ss)*n+j/ss]=uint8_t((total*255+ss*ss/2)/(ss*ss));
        }
    }
}
