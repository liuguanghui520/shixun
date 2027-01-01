// CarTwinHelios scene-only, prefiltered reflection atlas.
// Adapted from modeling/PVInspection/Finish04/Source/probes04.cpp: BVH,
// angular mip downsampling and Hammersley GGX convolution. Build via
// python tools/helios_probes.py from a VS x64 developer shell.
// Coordinates exactly as in the runtime vertex buffers: east, height, north.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <vector>
#include <string>
#include <thread>
#include <atomic>
#include <iomanip>
#include <stdexcept>
#include <chrono>
using namespace std;
using u8=uint8_t;
using u32=uint32_t;
constexpr float pi=3.141592653589793f,tau=2*pi;
constexpr int W=256,H=128;
struct V {
    float x=0,y=0,z=0;
    float operator[](int k) const {return k==0?x:k==1?y:z;}
    V operator+(V b)const{return{x+b.x,y+b.y,z+b.z};}
    V operator-(V b)const{return{x-b.x,y-b.y,z-b.z};}
    V operator*(V b)const{return{x*b.x,y*b.y,z*b.z};}
    V operator*(float k)const{return{x*k,y*k,z*k};}
    float dot(V b)const{return x*b.x+y*b.y+z*b.z;}
    V cross(V b)const{return{y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
    V unit()const{return *this*(1.f/sqrtf(max(1.e-19f,dot(*this))));}
    V rcp()const{return{1/(x+1.e-20f),1/(y+1.e-20f),1/(z+1.e-20f)};}
};
V sun;
int preset;
V probes[14]={{-64,2.4f,-63},{0,3.1f,-30},{70,2.9f,-22},
              {-59,2.7f,40},{0,3.8f,36},{70,3.1f,45}};
V lo(V a,V b){return{min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
V hi(V a,V b){return{max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
float sat(float x){return clamp(x,0.f,1.f);}
float smooth(float a,float b,float x){float y=sat((x-a)/(b-a));return y*y*(3-2*y);}
template<class T> T mix(T a,T b,float w){return a+(b-a)*w;}
float sq(float x){return x*x;}
float linear(u8 v){float x=v/255.f;return x<=.04045f?x/12.92f:powf((x+.055f)/1.055f,2.4f);}
struct Result {
    V c; float a;
    Result operator+(Result b)const{return{c+b.c,a+b.a};}
    Result operator-(Result b)const{return{c-b.c,a-b.a};}
    Result operator*(float k)const{return{c*k,a*k};}
};
template<class F> void parallel(int count,F f){
    vector<thread> pool;atomic<int> step(0);
    for(int i=0;i<min(3,count);i++)pool.emplace_back([&](){
        for(int j;(j=step.fetch_add(1))<count;)f(j);
    });
    for(auto &t:pool)t.join();
}
struct Vertex{V v,n;u8 r,g,b,ao;float u,t;u8 m,rough,role,strength;};
static_assert(sizeof(Vertex)==40);
struct Part{vector<Vertex> v;vector<u32> idx;};
struct Face{V a,e,f,N,base;float metal,rough,ao;int role,exclude;};
struct Bounds{V lo,hi;int start,count,child,dim;};
struct Ray {V origin,dir,inv; float dist;int found=-1;};
struct Scene{
    vector<Face> tris;
    vector<Bounds> bvh;
    void append(const Part& part,V offset,int exclude){
        for(size_t k=0;k<part.idx.size();k+=3){
            const auto&a=part.v.at(part.idx[k]);const auto&b=part.v.at(part.idx[k+1]);const auto&c=part.v.at(part.idx[k+2]);
            Face t={a.v+offset,b.v-a.v,c.v-a.v,(a.n+b.n+c.n).unit(),{linear(a.r),linear(a.g),linear(a.b)},
                    a.m/255.f,a.rough/255.f,(a.ao+b.ao+c.ao)/765.f,a.role,exclude};

            if(t.e.cross(t.f).dot(t.e.cross(t.f))>1.e-18f)tris.push_back(t);
        }
    }
    int split(int a,int b){
        V lower=tris[a].a,upper=lower;
        for(int i=a;i<b;i++){
            auto &t=tris[i];lower=lo(lower,t.a+lo({},lo(t.e,t.f)));upper=hi(upper,t.a+hi({},hi(t.e,t.f)));
        }
        int id=int(bvh.size());bvh.push_back({lower,upper,a,b-a,0,0});
        if(b-a>7){
            V side=upper-lower;int k=side.x>side.y?0:1;if(side.z>side[k])k=2;
            int m=(a+b)>>1;
            nth_element(tris.begin()+a,tris.begin()+m,tris.begin()+b,[k](const Face& x,const Face& y){
                return x.a[k]*3+x.e[k]+x.f[k]<y.a[k]*3+y.e[k]+y.f[k];});
            split(a,m);int right=split(m,b);bvh[id].child=right;bvh[id].dim=k;
        }
        return id;
    }
    template<bool any> bool trace(Ray& ray,int mask) const{
        int stack[64],cur=1;stack[0]=0;
        while(cur){
            int id=stack[--cur];auto &box=bvh[id];
            V at=(box.lo-ray.origin)*ray.inv,bt=(box.hi-ray.origin)*ray.inv;
            V enter=lo(at,bt),exit=hi(at,bt);
            if(max(0.f,max(enter.x,max(enter.y,enter.z)))>min(ray.dist,min(exit.x,min(exit.y,exit.z)))+.000002f)continue;
            if(box.child){
                bool pos=ray.dir[box.dim]>0;
                stack[cur++]=pos?box.child:id+1;
                stack[cur++]=pos?id+1:box.child;
                continue;
            }
            for(int j=box.start;j<box.start+box.count;j++){
                auto &t=tris[j];if(t.exclude==mask)continue;
                V h=ray.dir.cross(t.f);float det=t.e.dot(h);
                if(fabsf(det)<1.e-13f)continue;
                V s=ray.origin-t.a;float u=s.dot(h)/det;if(u<0||u>1)continue;
                V q=s.cross(t.e); float v=ray.dir.dot(q)/det;if(v<0||u+v>1)continue;
                float d=t.f.dot(q)/det;if(d<.0006f||d>=ray.dist)continue;
                if(any)return true;
                ray.dist=d;ray.found=j;
            }
        }
        return ray.found>=0;
    }
};
template<class T> void read(ifstream &stream,T* dest,size_t n){
    if(!stream.read((char*)dest,n*sizeof(T)))throw runtime_error("Invalid asset stream");
}
int integer(ifstream &f){int n;read(f,&n,1);return n;}
Part part(ifstream& f){
    int n=integer(f),count=integer(f);
    if(n<0||count<0||n>1000000||count>4000000||count%3)throw runtime_error("Invalid topology");
    Part result;result.v.resize(n);result.idx.resize(count);
    {float box[6];read(f,box,6);read(f,result.v.data(),n);}
    read(f,result.idx.data(),count);return result;
}
Part model(const string& dir,const string& key,int lod){
    ifstream input(dir+"/"+key+".bytes",ios::binary);
    if(integer(input)!=0x33415650)throw runtime_error(key);
    for(int i=0;i<lod;i++)part(input);
    return part(input);
}

void load(Scene& scene,const string& dir){
    scene.tris.reserve(900000);
    ifstream layout("layout.txt");
    string key;
    int count=0;
    while(layout>>key>>count){
        Part m=model(dir,key,1);
        for(int i=0;i<count;i++){
            V d;if(!(layout>>d.x>>d.z))throw runtime_error("Missing instance");
            scene.append(m,d,-1);
        }
    }
    if(scene.tris.size()<100000)throw runtime_error("Missing layout");
    ifstream plan(dir+"/HeliostatPlan.bytes",ios::binary);
    if(integer(plan)!=0x43535031)throw runtime_error("Missing CSP field");
    Part stem[2]={model(dir,"base",1),model(dir,"base",2)};
    Part dish[2]={model(dir,"dish",1),model(dir,"dish",2)};
    const V pivot={0,3.5f,0};
    int n=integer(plan);
    for(int i=0;i<n;i++){
        V p; read(plan,&p.x,1); read(plan,&p.z,1);
        float nearSq=1.e10f;
        for(auto v:probes)nearSq=min(nearSq,(v-p).dot(v-p));
        // Same pivot, azimuth convention and tracking solution as SolarPark.Orient.
        V N=preset==2 ? V{0,.99863f,-.05234f}.unit() :
            ((V{0,232,0}-(p+pivot)).unit()+sun).unit();
        V right=V{-N.z,0,N.x}.unit(),forward=right.cross(N);
        if(nearSq>sq(135.f)){
            // A 6 x 5 m mirror below the angular pixel budget keeps its extent,
            // tracking normal and back face; subpixel supports are dropped.
            V origin=p+pivot+N*.35f-right*3.f-forward*2.5f;
            V e=right*6.f,f=forward*5.f;
            scene.tris.push_back({origin,e,f,N,{},1,.08f,1,10,-1});
            scene.tris.push_back({origin+e+f,e*(-1.f),f*(-1.f),N,{},1,.08f,1,10,-1});
            continue;
        }
        int level=nearSq<sq(23.f)?0:1;
        scene.append(stem[level],p,-1);
        auto rotate=[&](V v){return right*v.x+N*v.y+forward*v.z;};
        Part tilted=dish[level];
        for(auto& v:tilted.v){v.v=pivot+rotate(v.v-pivot);v.n=rotate(v.n);}
        scene.append(tilted,p,-1);
    }
    scene.bvh.reserve(scene.tris.size()/2);scene.split(0,int(scene.tris.size()));
    cout<<"Heliostats "<<n<<" / triangles "<<scene.tris.size()<<" / nodes "<<scene.bvh.size()<<endl;
}

// The background is transparent. Reflected plant geometry includes the
// directional contribution at each preset and a low-frequency diffuse fill.
// No direct sun disc and no fixed sky/terrain pixels are stored.
Result capture(const Scene& scene,V p,V dir){
    Ray hit{p,dir,dir.rcp(),dir.y<0?min(1150.f,-p.y/dir.y):1150.f};
    if(!scene.trace<false>(hit,-2))return {};
    auto &f=scene.tris[hit.found];
    V q=p+dir*hit.dist, N=f.N,base=f.base;
    bool back=N.dot(dir)>0;
    if(back)N=N*(-1.f);
    float metal=f.metal,rough=f.rough,ao=f.ao;
    if(back && f.role==10){metal=.18f;rough=.57f;base={.37f,.39f,.4f};}
    const bool night=preset==2,gold=preset==1;
    V high=night?V{.055f,.091f,.18f}:gold?V{.48f,.53f,.68f}:V{.56f,.67f,.85f};
    V low=night?V{.017f,.025f,.042f}:gold?V{.35f,.21f,.11f}:V{.32f,.224f,.147f};
    V key=night?V{.098f,.153f,.27f}:gold?V{1.40f,.71f,.27f}:V{1.11f,.97f,.79f};
    float nl=sat(N.dot(sun)),nv=sat(-N.dot(dir));
    Ray shadow{q+N*.009f,sun,sun.rcp(),320.f};
    float vis=nl>0 && !scene.trace<true>(shadow,-2)?nl:0.f;
    V reflected=dir+N*(2*nv);
    V F=mix(V{.04f,.04f,.04f},base,metal);
    F=F+(V{1,1,1}-F)*powf(1-nv,5.f);
    V ambient=mix(low,high,.5f+.5f*N.y);
    V bounce=mix(low,high,smooth(-.21f,.32f,reflected.y));
    V diffuse=base*(1-metal);
    float glint=powf(sat((sun-dir).unit().dot(N)),mix(184.f,7.f,rough));
    V c=ambient*diffuse*ao+F*bounce*(ao*(1-.54f*rough));
    c=c+key*vis*(diffuse+F*(glint*(1.3f-rough)));
    if(f.role==10 && !back) c=bounce*V{.87f,.94f,.98f} + key*(glint*vis*.48f);
    if(f.role==11 && !night)c={3.6f,2.79f,1.63f};
    if(f.role==8 || f.role==9)c=c+base*(night?3.6f:.92f);
    if(f.role==7 && night)c=c+V{.47f,.243f,.103f}*(.56f+.25f*cosf(q.x*2.38f+q.z*1.18f));
    float coverage=expf(-hit.dist*.00135f)*(1.f-smooth(425.f,1060.f,hit.dist));
    return {c*coverage,coverage};
}

// GGX importance sampling. Hammersley sequence, alpha = perceptual roughness squared.
float radical(unsigned n){
    n=(n<<16)|(n>>16);
    n=((n&0x55555555u)<<1)|((n&0xaaaaaaaau)>>1);
    n=((n&0x33333333u)<<2)|((n&0xccccccccu)>>2);
    n=((n&0x0f0f0f0fu)<<4)|((n&0xf0f0f0f0u)>>4);
    n=((n&0x00ff00ffu)<<8)|((n&0xff00ff00u)>>8);
    return float(n)*2.3283064365386963e-10f;
}
V halfVector(int i,int samples,float a2){
    float v=radical(i),ang=tau*(i+.5f)/samples;
    float c=sqrtf((1-v)/(1+(a2-1)*v)),s=sqrtf(max(0.f,1-c*c));
    return {cosf(ang)*s,sinf(ang)*s,c};
}
V project(float u,float v){
    float theta=(u-.5f)*tau,phi=(v-.5f)*pi;
    float r=cosf(phi);return {sinf(theta)*r,sinf(phi),cosf(theta)*r};
}
struct Image{
    int w,h;
    vector<Result> px;
    Image(int a,int b):w(a),h(b),px(a*b){}
    Result& at(int x,int y){return px[y*w+x];}
    Result sample(float u,float v)const{
        float x=u*w-.5f,y=clamp(v*h-.5f,0.f,float(h-1));
        int xp=int(floorf(x)),yp=int(y);
        float fx=x-xp,fy=y-yp;
        int l=xp&(w-1),r=(xp+1)&(w-1);
        int t=yp*w,b=min(yp+1,h-1)*w;
        return mix(mix(px[t+l],px[t+r],fx),mix(px[b+l],px[b+r],fx),fy);
    }
};
void downsample(vector<Image>& mips){
    const auto& src=mips.back();Image dst(max(1,src.w/2),max(1,src.h/2));
    // Solid angle aware spherical mean.
    for(int y=0;y<dst.h;y++){
        int a=2*y,b=min(src.h-1,a+1);
        float ka=sinf(pi*(a+.5f)/src.h),kb=sinf(pi*(b+.5f)/src.h);
        for(int x=0;x<dst.w;x++){
            int q=2*x;
            auto s0=src.px[a*src.w+q]+src.px[a*src.w+q+1];
            auto s1=src.px[b*src.w+q]+src.px[b*src.w+q+1];
            dst.at(x,y)=(s0*ka+s1*kb)*(.5f/(ka+kb));
        }
    }
    mips.push_back(move(dst));
}
struct GGX{V l;float lod;};
Image convolve(const vector<Image>& levels,int m,int samples){
    Image dst(W>>m,H>>m);float rough=m/5.f,a2=sq(sq(rough));
    vector<GGX> sequence;double norm=0;
    for(int k=0;k<samples;k++){
        V h=halfVector(k,samples,a2),l=h*(2*h.z)-V{0,0,1};
        if(l.z<=0)continue;
        float density=a2/(4*pi*sq(h.z*h.z*(a2-1)+1));
        float lod=.5f*log2f(W*H/(2*pi*pi*samples*density));
        sequence.push_back({l,lod});norm+=l.z;
    }
    parallel(dst.h,[&](int y){
        for(int x=0;x<dst.w;x++){
            V pole=project((x+.5f)/dst.w,(y+.5f)/dst.h);
            V right=V{pole.z,0,-pole.x}.unit(),up=pole.cross(right);
            Result sum{};
            for(auto &g:sequence){
                V d=right*g.l.x+up*g.l.y+pole*g.l.z;
                float u=.5f+atan2f(d.x,d.z)/tau,v=.5f+asinf(clamp(d.y,-1.f,1.f))/pi;
                float scale=max(.045f,1-d.y*d.y);
                float t=clamp(g.lod-.25f*log2f(scale),0.f,7.f);int j=int(t);
                auto sample=mix(levels[j].sample(u,v),levels[j+1].sample(u,v),t-j);
                sum=sum+sample*g.l.z;
            }
            dst.at(x,y)=sum*(1.f/float(norm));
        }
    });
    return dst;
}
void render(const Scene& scene,ostream& out,V p,int aa){
    vector<Image> source;
    Image img(W,H);
    parallel(H,[&](int y){
        for(int x=0;x<W;x++){
            Result sum{};
            for(int j=0;j<aa;j++)for(int k=0;k<aa;k++){
                V dir=project((x+(j+.5f)/aa)/W,(y+(k+.5f)/aa)/H);
                sum=sum+capture(scene,p,dir);
            }
            img.at(x,y)=sum*(1.f/(aa*aa));
        }
    });
    source.push_back(move(img));
    for(int m=1;m<=8;m++)downsample(source);
    vector<Image> filtered;
    filtered.push_back(source[0]);
    int counts[]={0,96,192,512,1024,2048};
    for(int m=1;m<=5;m++)filtered.push_back(convolve(source,m,counts[m]));
    for(int m=6;m<=8;m++)downsample(filtered);
    auto byte=[](float v){return u8(lroundf(sat(v)*255.f));};
    for(const auto& layer:filtered)for(auto px:layer.px){
        if(!isfinite(px.a + px.c.x + px.c.y + px.c.z))throw runtime_error("Non-finite probe");
        // Store sqrt(linear RGB / 4) multiplied by coverage. Linear filtering
        // keeps edges dark-free; the shader unpremultiplies during decoding.
        auto pack=[&](float v){return byte(.5f*sqrtf(max(0.f,v*px.a)));};
        u8 pixel[]={pack(px.c.x),pack(px.c.y),pack(px.c.z),byte(px.a)};
        out.write((char*)pixel,4);
    }
    if(!out)throw runtime_error("Output failed");
}
int main(int argc,char**argv){
    if(argc!=2)return 1;
    for(int i=0;i<8;i++){
        float a=tau*i/8;
        probes[i+6]={180.f*sinf(a),1.73f,-180.f*cosf(a)};
    }
    probes[6]={9.25f,1.62f,-172.3f};
    auto start=chrono::steady_clock::now();
    try{
        ofstream out("HeliosEnv.bytes",ios::binary);
        u32 header[]={0x31564548,W,H,42};
        out.write((char*)header,sizeof(header));
        for(preset=0;preset<3;preset++){
            sun=(preset==1?V{-.97f,.42f,-.20f}:V{.69f,1,-1.04f}).unit();
            Scene scene; load(scene,argv[1]);
            for(int i=0;i<14;i++){
                render(scene,out,probes[i],3);
                cout<<"Baked "<<preset<<"/"<<i<<" in "<<chrono::duration<double>(
                    chrono::steady_clock::now()-start).count()<<" s cumulative"<<endl;
            }
        }
        out.close();
        if(!out)throw runtime_error("Could not flush");
    } catch(const exception& ex){cerr<<ex.what()<<endl;return 2;}
    return 0;
}
