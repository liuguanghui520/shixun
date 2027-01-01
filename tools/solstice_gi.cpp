// Static directional transport for the Solstice works. Unity coordinates, metres.
// Built and called only by solstice_gi.py. No engine or graphics runtime needed.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <thread>
#include <vector>
#include <atomic>
#include <numeric>
using namespace std;
using Byte=uint8_t;
#ifdef _WIN32
#define GI_API extern "C" __declspec(dllexport)
#else
#define GI_API extern "C"
#endif
namespace {
struct V {
    float x,y,z;
    float at(int d) const {return d==0?x:d==1?y:z;}
    V operator+(V q) const{return{x+q.x,y+q.y,z+q.z};}
    V operator-(V q) const{return{x-q.x,y-q.y,z-q.z};}
    V operator*(float f) const{return{x*f,y*f,z*f};}
    V operator*(V q) const{return{x*q.x,y*q.y,z*q.z};}
    V cross(V q) const{return{y*q.z-z*q.y,z*q.x-x*q.z,x*q.y-y*q.x};}
    float dot(V q) const{return x*q.x+y*q.y+z*q.z;}
    V unit() const{return *this*(1.f/sqrtf(max(1.e-20f,dot(*this))));}
    V inv() const{return{1/(x+1e-17f),1/(y+1e-17f),1/(z+1e-17f)};}
};
float sat(float x){return min(1.f,max(0.f,x));}
float srgb(Byte x){float t=x/255.f;return t*(t*(t*.305306011f+.682171111f)+.012522878f);}
V low(V a,V b){return{min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
V high(V a,V b){return{max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
struct Box {
    V a={1e8f,1e8f,1e8f},b={-1e8f,-1e8f,-1e8f};
    void join(const Box& q){a=low(a,q.a);b=high(b,q.b);}
    float cost()const{V d=b-a;return d.x*d.y+d.y*d.z+d.z*d.x;}
};
struct PV {V p,n;Byte r,g,b,a;float u,v;Byte m,rough,role,w;};
static_assert(sizeof(PV)==40);
struct Face {V a,e,f,n;float albedo;};
struct Key {Box bb;V c;int id;};
struct Node {Box bb; int base,count;};
struct Ray {V p,d,inv;float stop;int found;};
struct Scene {
    vector<Face> tris;
    vector<Node> nodes;
    vector<Key> keys;
    void append(const PV* p,const uint32_t* indices,int count,V offset){
        for(int i=0;i<count;i+=3){
            auto& a=p[indices[i]];auto& b=p[indices[i+1]];auto& c=p[indices[i+2]];
            V e=b.p-a.p,f=c.p-a.p,n=e.cross(f);
            if(n.dot(n)<1.e-20f)continue;
            if(n.dot(a.n+b.n+c.n)<0)n=n*(-1.f);
            float m=a.m/255.f;
            // Approximate diffuse energy carried by painted metal, insulation and masonry.
            float albedo=(.23f*srgb(a.r)+.68f*srgb(a.g)+.09f*srgb(a.b))*(1.f-.78f*m);
            tris.push_back({a.p+offset,e,f,n.unit(),albedo});
        }
    }
    // Binned SAH prevents a long roof or one cross-site pipe polluting
    // the cost of tracing the millions of probes in the open forecourt.
    void split(int id,int a,int b,int depth){
        constexpr int B=10;
        Box bb,centers;
        for(int i=a;i<b;i++){
            bb.join(keys[i].bb);
            V q=keys[i].c;centers.join({q,q});
        }
        nodes[id]={bb,a,b-a};
        if(b-a<=5||depth>=48)return;
        float best=bb.cost()*(b-a-.5f),cut=0;
        int axis=-1;
        for(int k=0;k<3;k++){
            float x=centers.a.at(k),dx=centers.b.at(k)-x;
            if(dx<1.e-6f)continue;
            Box bins[B];int count[B]={};
            for(int i=a;i<b;i++){
                int j=min(B-1,int((keys[i].c.at(k)-x)*(B/dx)));
                count[j]++;bins[j].join(keys[i].bb);
            }
            float right[B]={};Box q;int m=0;
            for(int i=B-1;i>=1;i--){
                q.join(bins[i]);m+=count[i];
                if(m)right[i]=q.cost()*m;
            }
            Box l;m=0;
            for(int i=0;i<B-1;i++){
                l.join(bins[i]);m+=count[i];if(!m||m==b-a)continue;
                float v=right[i+1]+l.cost()*m;
                if(v<best){best=v;axis=k;cut=x+dx*((i+1)/float(B));}
            }
        }
        if(axis<0)return;
        int mid=int(partition(keys.begin()+a,keys.begin()+b,[=](const Key& v){return v.c.at(axis)<cut;})-keys.begin());
        if(mid<=a||mid>=b)return;
        int next=int(nodes.size());nodes.resize(next+2);nodes[id].base=next;nodes[id].count=-1-axis;
        split(next,a,mid,depth+1);split(next+1,mid,b,depth+1);
    }
    void prepare(){
        keys.resize(tris.size());
        for(int i=0;i<int(tris.size());i++){
            const Face& t=tris[i];V b=t.a+t.e,c=t.a+t.f;
            keys[i]={{low(t.a,low(b,c)),high(t.a,high(b,c))},(t.a+b+c)*(1.f/3),i};
        }
        nodes.reserve(tris.size());nodes.resize(1);split(0,0,int(keys.size()),0);
        vector<Face> ordered;ordered.reserve(tris.size());
        for(auto& k:keys)ordered.push_back(tris[k.id]);
        ordered.swap(tris);vector<Key>().swap(keys);
    }
    void trace(Ray& r)const{
        int todo[52]={};int len=1;
        while(len){
            const Node& n=nodes[todo[--len]];
            V p=(n.bb.a-r.p)*r.inv,q=(n.bb.b-r.p)*r.inv;
            V nearP=low(p,q),farP=high(p,q);
            if(max(0.f,max(nearP.x,max(nearP.y,nearP.z)))>min(r.stop,min(farP.x,min(farP.y,farP.z)))+.000001f)continue;
            if(n.count<0){
                int s=r.d.at(-n.count-1)<0.f;
                todo[len++]=n.base+1-s;todo[len++]=n.base+s;
                continue;
            }
            for(int i=n.base;i<n.base+n.count;i++){
                const auto& t=tris[i];
                V h=r.d.cross(t.f);float det=t.e.dot(h);
                if(fabsf(det)<1e-13f)continue;
                V s=r.p-t.a;float u=s.dot(h)/det;if(u<0||u>1)continue;
                V k=s.cross(t.e);float v=r.d.dot(k)/det;if(v<0||u+v>1)continue;
                float dist=k.dot(t.f)/det;
                if(dist>.00045f&&dist<r.stop){r.stop=dist;r.found=i;}
            }
        }
    }
};
Scene scene;

struct Pattern {
    vector<V> rays;
    Pattern(int upper,int lower,int seed){
        for(int half=0;half<2;half++){
            int count=half?lower:upper;
            // Opposite azimuth pairs integrate an open hemisphere exactly.
            for(int i=0;i<count/2;i++){
                float y=(2*i+1.f)/count;
                float angle=seed*.0981747704f+i*2.39996323f+half*.7635f+.0271f;
                float xz=sqrtf(1-y*y);
                V d={xz*cosf(angle),half?-y:y,xz*sinf(angle)};
                rays.push_back(d);rays.push_back({-d.x,d.y,-d.z});
            }
        }
    }
};
void gather(const V& p,const Pattern& set,int up,int down,float radius,float* out){
    float mx=0,mz=0,open=0,cosine=0,ground=0,bounce=0,contact=0,back=0;
    for(auto d:set.rays){
        bool upper=d.y>0;
        Ray r{p,d,d.inv(),upper?370.f:min(170.f,p.y/-d.y),-1};
        scene.trace(r);
        if(r.found<0){
            if(upper){mx+=d.x;mz+=d.z;open++;cosine+=2*d.y;}
            else ground+=1;
            continue;
        }
        const Face& f=scene.tris[r.found];
        float facing=-d.dot(f.n);
        if(facing<-.005f){back++;continue;}
        float height=p.y+d.y*r.stop;
        float dist=r.stop/radius;
        contact+=1.f/(1.f+dist*dist);
        if(!upper&&height<.58f&&f.n.y>.72f){
            // A concrete apron is also a source of warm ground return.
            ground+=.74f+.26f*sat(f.albedo*2.2f);
        }else{
            float exposure=.42f+.58f*sat(.5f+.5f*f.n.y);
            bounce+=f.albedo*exposure*(.5f+.5f*sat(facing));
        }
    }
    float count=float(up+down);
    // Back-facing first hits flag a probe inside a solid. A low-confidence
    // point must not contribute even one colour channel across the boundary.
    float valid=sat((.48f-back/count)/.36f);
    out[0]=.5f+1.76f*mx/up;
    out[1]=.5f+1.76f*mz/up;
    out[2]=open/up;
    out[3]=cosine/up;
    out[4]=ground/down;
    out[5]=min(1.f,3.f*bounce/count);
    out[6]=min(1.f,2.f*contact/count);
    out[7]=valid*valid*(3-2*valid);
}
}

GI_API void giClear(){scene=Scene{};}
GI_API void giAdd(const PV* verts,const uint32_t* idx,int ni,float x,float z){scene.append(verts,idx,ni,{x,0,z});}
GI_API int giPrepare(){scene.prepare();return int(scene.tris.size());}
GI_API void giBake(const V* points,int count,int upper,int lower,float radius,float* dest){
    vector<Pattern> sets;
    for(int j=0;j<32;j++)sets.emplace_back(upper,lower,j);
    atomic<int> next(0);
    auto worker=[&](){
        for(int j;(j=next.fetch_add(64))<count;){
            for(int i=j;i<min(count,j+64);i++){
                uint32_t hash=uint32_t(i)*2654435761u;
                gather(points[i],sets[(hash^(hash>>13))&31],upper,lower,radius,dest+8*i);
            }
        }
    };
    thread helper(worker);
    worker();helper.join();
}
