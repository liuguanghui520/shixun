// Deterministic, cosine-weighted near occlusion. The packed 40-byte vertices
// are already in Y-up engine coordinates. Never alters authoring meshes.
#include <cmath>
#include <algorithm>
#include <vector>
#include <cstdint>
#include <thread>
#include <atomic>
using namespace std;
struct P {
 float x,y,z;
 float operator[](int i) const { return i==0?x:i==1?y:z; }
 P operator+(P b)const{return{x+b.x,y+b.y,z+b.z};}
 P operator-(P b)const{return{x-b.x,y-b.y,z-b.z};}
 P operator*(float k)const{return{x*k,y*k,z*k};}
 float dot(P b)const{return x*b.x+y*b.y+z*b.z;}
 P cross(P b)const{return{y*b.z-z*b.y,z*b.x-x*b.z,x*b.y-y*b.x};}
 P unit()const{return (*this)*(1.f/sqrtf(max(dot(*this),1e-16f)));}
};
P low(P a,P b){return{min(a.x,b.x),min(a.y,b.y),min(a.z,b.z)};}
P high(P a,P b){return{max(a.x,b.x),max(a.y,b.y),max(a.z,b.z)};}
struct V {P p,n; uint8_t rgb[3],ao;float u,v;uint8_t params[4];};
static_assert(sizeof(V)==40);
struct Tri {P a,b,c,mid;};
struct Node {P lo,hi; int left,right,start,count;};
struct Tree {
 vector<Tri> ts; vector<Node> tree;
 int make(int l,int r){
   P mn=ts[l].a,mx=mn;
   for(int i=l;i<r;i++){
     auto &t=ts[i]; mn=low(mn,low(t.a,low(t.b,t.c)));mx=high(mx,high(t.a,high(t.b,t.c)));
   }
   int at=(int)tree.size(); tree.push_back({mn,mx,0,0,l,r-l});
   if(r-l>7){
      P ext=mx-mn;int axis=ext.x>ext.y?0:1;if(ext.z>ext[axis])axis=2;
      int m=(l+r)/2;
      nth_element(ts.begin()+l,ts.begin()+m,ts.begin()+r,[axis](const Tri&a,const Tri&b){return a.mid[axis]<b.mid[axis];});
      int a=make(l,m),b=make(m,r);tree[at].left=a;tree[at].right=b;
   }
   return at;
 }
 bool hidden(int i,P o,P d,P inv,float farT)const{
   const auto &node=tree[i];
   float nearT=0;
   for(int k=0;k<3;k++){
     float s=(node.lo[k]-o[k])*inv[k],t=(node.hi[k]-o[k])*inv[k];
     nearT=max(nearT,min(s,t)); farT=min(farT,max(s,t)); if(nearT>farT+.000001f)return false;
   }
   if(node.left)return hidden(node.left,o,d,inv,farT+.00001f)||hidden(node.right,o,d,inv,farT+.00001f);
   for(int j=node.start;j<node.start+node.count;j++){
     auto &t=ts[j];P e=t.b-t.a,f=t.c-t.a,h=d.cross(f);float det=e.dot(h);
     if(fabsf(det)<1.e-13f)continue;
     P s=o-t.a; float u=s.dot(h)/det;if(u<0||u>1)continue;
     P q=s.cross(e);float v=d.dot(q)/det;if(v<0||u+v>1)continue;
     float dist=f.dot(q)/det;if(dist>.0002f && dist<farT+.00001f)return true;
   }
   return false;
 }
};
extern "C" __declspec(dllexport) void Occlude(V* data,int n,const unsigned* faces,int count,float reach,int samples,int threads){
 Tree t;t.ts.reserve(count);
 for(int i=0;i<count;i++){
    auto ix=faces+3*i;P a=data[ix[0]].p,b=data[ix[1]].p,c=data[ix[2]].p;
    t.ts.push_back({a,b,c,(a+b+c)*.3333333f});
 }
 t.make(0,count);vector<P> dirs;
 for(int i=0;i<samples;i++){
    float r=sqrtf((i+.5f)/samples),a=2.39996323f*i; dirs.push_back({r*cosf(a),r*sinf(a),sqrtf(1-r*r)});
 }
 atomic<int> cursor(0);vector<thread> pool;
 for(int w=0;w<threads;w++)pool.emplace_back([&](){
   while(true){
    int first=cursor.fetch_add(96);if(first>=n)return;
    for(int i=first;i<min(first+96,n);i++){
      V &v=data[i];P N=v.n.unit(),a=N.cross(fabsf(N.y)<.9f?P{0,1,0}:P{1,0,0}).unit(),b=N.cross(a);
      float occ=0;P o=v.p+N*.0014f;
      for(int k=0;k<samples;k++){
        P d=a*dirs[k].x+b*dirs[k].y+N*dirs[k].z;
        P inv={1.f/(d.x+1e-19f),1.f/(d.y+1e-19f),1.f/(d.z+1e-19f)};
        float rad=reach*(.35f+.65f*((k*13)%samples)/(samples-1));
        if(t.hidden(0,o,d,inv,rad))occ+=1;
        else if(o.y+rad*d.y<0)occ+=.4f;
      }
      v.ao=(uint8_t)(255.f*(1.f-.76f*occ/samples)+.5f);
    }
   }
 });
 for(auto &w:pool)w.join();
}
