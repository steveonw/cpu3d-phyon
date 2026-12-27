#include <immintrin.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>
#include <array>
#include <limits>
#include <memory>
#include <omp.h>
struct T{float ax,ay,bx,by,cx,cy,det,za,zb,zc;int xmin,xmax,ymin,ymax;};
static void tiled_draw(int W,int H,const float*qx,const float*qy,const float*qz,const uint32_t*f,int nf,float*z,uint32_t*ids,int workers,int tile){
 int tx=(W+tile-1)/tile,ty=(H+tile-1)/tile,nt=tx*ty;
 static std::vector<T> tr;tr.resize(nf); static std::vector<std::vector<int>> bins;bins.resize(workers*nt);for(auto&v:bins)v.clear();
 // Each worker owns a contiguous triangle range; tile lists preserve original
 // triangle order to preserve strict depth-test tie behavior.
 #pragma omp parallel num_threads(workers)
 {
  int th=omp_get_thread_num(),nth=omp_get_num_threads();
  for(int k=int((int64_t)nf*th/nth);k<int((int64_t)nf*(th+1)/nth);k++){
   auto a=f[3*k],b=f[3*k+1],c=f[3*k+2];T t;
   t.ax=qx[a]-.5f;t.ay=qy[a]-.5f;t.bx=qx[b]-qx[a];t.by=qy[b]-qy[a];t.cx=qx[c]-qx[a];t.cy=qy[c]-qy[a];t.det=t.bx*t.cy-t.cx*t.by;
   if(std::abs(t.det)<1e-10f)continue;
   t.xmin=int(std::ceil(std::max(0.f,t.ax+std::min({0.f,t.bx,t.cx}))));t.xmax=int(std::floor(std::min(float(W-1),t.ax+std::max({0.f,t.bx,t.cx}))));
   t.ymin=int(std::ceil(std::max(0.f,t.ay+std::min({0.f,t.by,t.cy}))));t.ymax=int(std::floor(std::min(float(H-1),t.ay+std::max({0.f,t.by,t.cy}))));
   if(t.xmin>t.xmax||t.ymin>t.ymax)continue;
   t.za=qz[a];t.zb=qz[b];t.zc=qz[c];tr[k]=t;
   for(int yy=t.ymin/tile;yy<=t.ymax/tile;yy++)for(int xx=t.xmin/tile;xx<=t.xmax/tile;xx++)bins[th*nt+yy*tx+xx].push_back(k);
  }
 }
 const __m256 lanes=_mm256_setr_ps(0,1,2,3,4,5,6,7),one=_mm256_set1_ps(1.f),eps=_mm256_set1_ps(-1e-5f);
 #pragma omp parallel for num_threads(workers) schedule(dynamic,1)
 for(int ti=0;ti<nt;ti++){
  int x0=(ti%tx)*tile,y0=(ti/tx)*tile,x1=std::min(W-1,x0+tile-1),y1=std::min(H-1,y0+tile-1);
  for(int th=0;th<workers;th++)for(int k:bins[th*nt+ti]){
   const T&t=tr[k];int xmin=std::max(x0,t.xmin),xmax=std::min(x1,t.xmax),ymin=std::max(y0,t.ymin),ymax=std::min(y1,t.ymax);
   for(int y=ymin;y<=ymax;y++){
    int x=xmin;float dy=y-t.ay;
    if(x+7<=xmax){
     auto ax=_mm256_set1_ps(t.ax),cy=_mm256_set1_ps(t.cy),cxdy=_mm256_set1_ps(dy*t.cx),bxdy=_mm256_set1_ps(dy*t.bx),by=_mm256_set1_ps(t.by),det=_mm256_set1_ps(t.det),za=_mm256_set1_ps(t.za),zb=_mm256_set1_ps(t.zb),zc=_mm256_set1_ps(t.zc);
     for(;x+7<=xmax;x+=8){
      auto dx=_mm256_sub_ps(_mm256_add_ps(_mm256_set1_ps(float(x)),lanes),ax);
      auto u=_mm256_div_ps(_mm256_sub_ps(_mm256_mul_ps(dx,cy),cxdy),det),v=_mm256_div_ps(_mm256_sub_ps(bxdy,_mm256_mul_ps(dx,by)),det),w=_mm256_sub_ps(_mm256_sub_ps(one,u),v);
      auto d=_mm256_add_ps(_mm256_add_ps(_mm256_mul_ps(za,w),_mm256_mul_ps(zb,u)),_mm256_mul_ps(zc,v));int j=y*W+x;
      auto mask=_mm256_and_ps(_mm256_and_ps(_mm256_cmp_ps(u,eps,_CMP_GE_OQ),_mm256_cmp_ps(v,eps,_CMP_GE_OQ)),_mm256_and_ps(_mm256_cmp_ps(w,eps,_CMP_GE_OQ),_mm256_cmp_ps(d,_mm256_loadu_ps(z+j),_CMP_GT_OQ)));
      if(_mm256_movemask_ps(mask)){_mm256_maskstore_ps(z+j,_mm256_castps_si256(mask),d);_mm256_maskstore_epi32(reinterpret_cast<int*>(ids+j),_mm256_castps_si256(mask),_mm256_set1_epi32(k+1));}
     }
    }
    for(;x<=xmax;x++){float u=((x-t.ax)*t.cy-dy*t.cx)/t.det,v=(dy*t.bx-(x-t.ax)*t.by)/t.det,w=1-u-v;if(std::min({w,u,v})< -1e-5f)continue;int j=y*W+x;float d=t.za*w+t.zb*u+t.zc*v;if(d<=z[j])continue;z[j]=d;ids[j]=k+1;}
   }
  }
 }
}

struct XV{float x,y,d;};
struct CV{float x,y,z;std::array<float,3> c;};
struct Local{std::vector<uint32_t> inds;std::vector<CV> extra;};
static inline float mdot(const float* m,float x,float y,float z){return std::fma(z,m[2],std::fma(y,m[1],x*m[0]));}
extern "C" int perspective_fast(int W,int H,int nv,int nf,const float* pos,const uint32_t* faces,const float* shaded,const float* eye,const float* axes,float focal,float nearp,float fog,uint8_t* im,float* zz,int workers){
 const float *px=pos,*py=pos+nv,*pz=pos+2*nv;
 static std::vector<float> cx,cy,cd,qx,qy,qz;
 static std::vector<int> masks;
 cx.resize(nv);cy.resize(nv);cd.resize(nv);qx.resize(nv);qy.resize(nv);qz.resize(nv);masks.resize(nv);
 float hw=W*.5f,hh=H*.5f,frx=hw/focal,fry=hh/focal;
 auto dotv=[](__m256 x,__m256 y,__m256 z,const float*m){return _mm256_fmadd_ps(z,_mm256_set1_ps(m[2]),_mm256_fmadd_ps(y,_mm256_set1_ps(m[1]),_mm256_mul_ps(x,_mm256_set1_ps(m[0]))));};
 auto fp=_mm256_set1_ps(focal),nearv=_mm256_set1_ps(nearp),one=_mm256_set1_ps(1.f);
 auto cmpbit=[](__m256 mask,int bit){return _mm256_and_si256(_mm256_castps_si256(mask),_mm256_set1_epi32(bit));};
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int i=0;i<nv/8;i++){
  int k=8*i;
  auto x=_mm256_sub_ps(_mm256_loadu_ps(px+k),_mm256_set1_ps(eye[0])),y=_mm256_sub_ps(_mm256_loadu_ps(py+k),_mm256_set1_ps(eye[1])),z=_mm256_sub_ps(_mm256_loadu_ps(pz+k),_mm256_set1_ps(eye[2]));
  auto X=dotv(x,y,z,axes),Y=dotv(x,y,z,axes+3),D=dotv(x,y,z,axes+6);
  _mm256_storeu_ps(cx.data()+k,X);_mm256_storeu_ps(cy.data()+k,Y);_mm256_storeu_ps(cd.data()+k,D);
  auto xd=_mm256_mul_ps(_mm256_set1_ps(frx),D),yd=_mm256_mul_ps(_mm256_set1_ps(fry),D);
  auto m=cmpbit(_mm256_cmp_ps(D,nearv,_CMP_LT_OQ),1);
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,_mm256_sub_ps(_mm256_setzero_ps(),xd),_CMP_LT_OQ),2));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,xd,_CMP_GT_OQ),4));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,_mm256_sub_ps(_mm256_setzero_ps(),yd),_CMP_LT_OQ),8));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,yd,_CMP_GT_OQ),16));_mm256_storeu_si256((__m256i*)(masks.data()+k),m);
  auto inv=_mm256_div_ps(one,_mm256_max_ps(D,nearv));
  _mm256_storeu_ps(qx.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,X),inv,_mm256_set1_ps(hw)));
  _mm256_storeu_ps(qy.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,Y),inv,_mm256_set1_ps(hh)));
  _mm256_storeu_ps(qz.data()+k,inv);
 }
 for(int k=nv/8*8;k<nv;k++){
  float x=px[k]-eye[0],y=py[k]-eye[1],z=pz[k]-eye[2];float X=mdot(axes,x,y,z),Y=mdot(axes+3,x,y,z),D=mdot(axes+6,x,y,z);
  cx[k]=X;cy[k]=Y;cd[k]=D;int m=0;if(D<nearp)m|=1;if(X<-frx*D)m|=2;if(X>frx*D)m|=4;if(Y<-fry*D)m|=8;if(Y>fry*D)m|=16;masks[k]=m;
  float inv=1.f/std::max(D,nearp);qx[k]=std::fma(focal*X,inv,hw);qy[k]=std::fma(focal*Y,inv,hh);qz[k]=inv;
 }
 // Parallel near clipping in contiguous source-face ranges; concatenate in
 // original triangle order to preserve strict depth tie behavior.
 static std::vector<Local> locals;locals.resize(workers);
 #pragma omp parallel num_threads(workers)
 {
  int th=omp_get_thread_num(),nth=omp_get_num_threads();auto& L=locals[th];L.inds.clear();L.extra.clear();
  for(int k=int((int64_t)nf*th/nth);k<int((int64_t)nf*(th+1)/nth);k++){
   uint32_t a=faces[k*3],b=faces[k*3+1],c=faces[k*3+2];
   if(masks[a]&masks[b]&masks[c])continue;
   if(!((masks[a]|masks[b]|masks[c])&1)){L.inds.push_back(a);L.inds.push_back(b);L.inds.push_back(c);continue;}
   uint32_t in[3]={a,b,c},out[5];int n=0;
   for(int j=0;j<3;j++){
    uint32_t t=in[j],u=in[(j+1)%3];bool ai=cd[t]>=nearp,bi=cd[u]>=nearp;if(ai)out[n++]=t;
    if(ai!=bi){
     float f=(nearp-cd[t])/(cd[u]-cd[t]);float X=cx[t]+(cx[u]-cx[t])*f,Y=cy[t]+(cy[u]-cy[t])*f,inv=1.f/nearp;
     CV q{std::fma(focal*X,inv,hw),std::fma(focal*Y,inv,hh),inv,{}};
     for(int k0=0;k0<3;k0++)q.c[k0]=shaded[t*3+k0]+f*(shaded[u*3+k0]-shaded[t*3+k0]);
     out[n++]=nv+L.extra.size();L.extra.push_back(q);
    }
   }
   for(int j=1;j+1<n;j++){L.inds.push_back(out[0]);L.inds.push_back(out[j]);L.inds.push_back(out[j+1]);}
  }
 }
 std::vector<size_t> offs(workers+1),coffs(workers+1);
 for(int t=0;t<workers;t++){offs[t+1]=offs[t]+locals[t].inds.size();coffs[t+1]=coffs[t]+locals[t].extra.size();}
 qx.resize(nv+coffs.back());qy.resize(nv+coffs.back());qz.resize(nv+coffs.back());
 static std::vector<uint32_t> inds,ids;static std::vector<std::array<float,3>> extra;
 inds.resize(offs.back());extra.resize(coffs.back());ids.resize((size_t)W*H);
 #pragma omp parallel for num_threads(workers)
 for(int t=0;t<workers;t++){
  auto &L=locals[t];
  for(size_t i=0;i<L.inds.size();i++){uint32_t j=L.inds[i];inds[offs[t]+i]=j<nv?j:j+coffs[t];}
  for(size_t i=0;i<L.extra.size();i++){auto&q=L.extra[i];size_t k=nv+coffs[t]+i;qx[k]=q.x;qy[k]=q.y;qz[k]=q.z;extra[coffs[t]+i]=q.c;}
 }
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){zz[j]=-std::numeric_limits<float>::infinity();ids[j]=0;}
 tiled_draw(W,H,qx.data(),qy.data(),qz.data(),inds.data(),int(inds.size()/3),zz,ids.data(),workers,32);
 // Deferred screen-space vertex color interpolation on the winning triangle.
 // Same vertex shading and sky/haze as the original adapter.
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){
  if(!ids[j]){float k=float(j/W)/float(H);im[j*3]=uint8_t(185+32*k);im[j*3+1]=uint8_t(211+18*k);im[j*3+2]=uint8_t(221+11*k);continue;}
  uint32_t a=inds[3*(ids[j]-1)],b=inds[3*(ids[j]-1)+1],c=inds[3*(ids[j]-1)+2];float ax=qx[a]-.5f,ay=qy[a]-.5f,bx=qx[b]-qx[a],by=qy[b]-qy[a],cx_=qx[c]-qx[a],cy_=qy[c]-qy[a],det=bx*cy_-cx_*by;
  float dx=float(j%W)-ax,dy=float(j/W)-ay,u=(dx*cy_-dy*cx_)/det,v=(dy*bx-dx*by)/det,t=1-u-v;
  auto getc=[&](uint32_t id,int k){return id<nv?shaded[3*id+k]:extra[id-nv][k];};
  float dist=1.f/zz[j],haze=std::clamp((dist-3.5f)*fog,0.f,.55f);haze*=haze*(3-2*haze);
  const float fogc[3]={181,206,207};
  for(int k=0;k<3;k++){float val=t*getc(a,k)+u*getc(b,k)+v*getc(c,k);uint8_t base=(uint8_t)std::clamp(val+.5f,0.f,255.f);im[j*3+k]=(uint8_t)(base*(1-haze)+fogc[k]*haze+.5f);}
 }
 return int(inds.size()/3);
}


struct QV{float x,y,z;std::array<float,3> c,n;uint8_t mat;};
struct QLocal{std::vector<uint32_t> inds;std::vector<QV> extra;};
struct V3{float x,y,z;};
static inline V3 add3(V3 a,V3 b){return {a.x+b.x,a.y+b.y,a.z+b.z};}
static inline V3 mul3(V3 a,float b){return {a.x*b,a.y*b,a.z*b};}
static inline float dot3(V3 a,V3 b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static inline V3 norm3(V3 a){return mul3(a,1.f/std::sqrt(std::max(1.e-20f,dot3(a,a))));}
static inline float clampf(float a){return std::clamp(a,0.f,1.f);}
static inline float shadowvis(V3 p,V3 n,int size,const float*sp,const float*depth){
 if(size<=0)return 1.f;
 float scale=sp[11];p=add3(p,mul3(n,1.1f/scale));
 float x=(dot3(p,{sp[0],sp[1],sp[2]})-sp[9])*scale+size*.5f;
 float y=(sp[10]-dot3(p,{sp[3],sp[4],sp[5]}))*scale+size*.5f;
 if(x<1||x>=size-2||y<1||y>=size-2)return 1.f;
 float d=dot3(p,{sp[6],sp[7],sp[8]})+.55f/scale;int a=int(x),b=int(y);
 float fx=x-a,fy=y-b,lit=0;
 for(int dy=-1;dy<=2;dy++){
   float wy=dy==-1?1-fy:dy==2?fy:1;
   for(int dx=-1;dx<=2;dx++){float wx=dx==-1?1-fx:dx==2?fx:1;lit+=wx*wy*(d>=depth[(b+dy)*size+a+dx]);}
 }
 return lit/9.f;
}
extern "C" int perspective_combined(int W,int H,int nv,int nf,const float* pos,const uint32_t* faces,const float* shaded,const float* eye,const float* axes,float focal,float nearp,float fog,uint8_t* im,float* zz,int workers,const float* normals,const uint8_t* mat,const float* matparams,int shadow_size,const float* sp,const float* shadow,int nparts,const int* ranges,const float* bounds){
 const float *px=pos,*py=pos+nv,*pz=pos+2*nv;
 static std::vector<float> cx,cy,cd,qx,qy,qz;
 static std::vector<int> masks;
 cx.resize(nv);cy.resize(nv);cd.resize(nv);qx.resize(nv);qy.resize(nv);qz.resize(nv);masks.resize(nv);
 float hw=W*.5f,hh=H*.5f,frx=hw/focal,fry=hh/focal;
 static std::vector<uint8_t> active,blocks;active.assign(nparts,1);blocks.assign((nv+7)/8,0);
 for(int k=0;k<nparts;k++){
   int common=31;
   const float* b=bounds+6*k;
   for(int j=0;j<8;j++){
     float x=b[(j&1)?3:0]-eye[0],y=b[(j&2)?4:1]-eye[1],z=b[(j&4)?5:2]-eye[2];
     float X=mdot(axes,x,y,z),Y=mdot(axes+3,x,y,z),D=mdot(axes+6,x,y,z);
     int m=0;if(D<nearp-.0001f)m|=1;
     if(X<-frx*D-.001f)m|=2;if(X>frx*D+.001f)m|=4;
     if(Y<-fry*D-.001f)m|=8;if(Y>fry*D+.001f)m|=16;
     common&=m;
   }
   if(common){active[k]=0;continue;}
   int a=ranges[4*k]/8,b0=(ranges[4*k+1]+7)/8;
   std::fill(blocks.begin()+a,blocks.begin()+b0,uint8_t(1));
 }
 // A vertex SIMD block spanning two adjacent modules remains enabled if either is visible.
 
 auto dotv=[](__m256 x,__m256 y,__m256 z,const float*m){return _mm256_fmadd_ps(z,_mm256_set1_ps(m[2]),_mm256_fmadd_ps(y,_mm256_set1_ps(m[1]),_mm256_mul_ps(x,_mm256_set1_ps(m[0]))));};
 auto fp=_mm256_set1_ps(focal),nearv=_mm256_set1_ps(nearp),one=_mm256_set1_ps(1.f);
 auto cmpbit=[](__m256 mask,int bit){return _mm256_and_si256(_mm256_castps_si256(mask),_mm256_set1_epi32(bit));};
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int i=0;i<nv/8;i++){
  if(!blocks[i])continue;int k=8*i;
  auto x=_mm256_sub_ps(_mm256_loadu_ps(px+k),_mm256_set1_ps(eye[0])),y=_mm256_sub_ps(_mm256_loadu_ps(py+k),_mm256_set1_ps(eye[1])),z=_mm256_sub_ps(_mm256_loadu_ps(pz+k),_mm256_set1_ps(eye[2]));
  auto X=dotv(x,y,z,axes),Y=dotv(x,y,z,axes+3),D=dotv(x,y,z,axes+6);
  _mm256_storeu_ps(cx.data()+k,X);_mm256_storeu_ps(cy.data()+k,Y);_mm256_storeu_ps(cd.data()+k,D);
  auto xd=_mm256_mul_ps(_mm256_set1_ps(frx),D),yd=_mm256_mul_ps(_mm256_set1_ps(fry),D);
  auto m=cmpbit(_mm256_cmp_ps(D,nearv,_CMP_LT_OQ),1);
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,_mm256_sub_ps(_mm256_setzero_ps(),xd),_CMP_LT_OQ),2));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,xd,_CMP_GT_OQ),4));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,_mm256_sub_ps(_mm256_setzero_ps(),yd),_CMP_LT_OQ),8));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,yd,_CMP_GT_OQ),16));_mm256_storeu_si256((__m256i*)(masks.data()+k),m);
  auto inv=_mm256_div_ps(one,_mm256_max_ps(D,nearv));
  _mm256_storeu_ps(qx.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,X),inv,_mm256_set1_ps(hw)));
  _mm256_storeu_ps(qy.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,Y),inv,_mm256_set1_ps(hh)));
  _mm256_storeu_ps(qz.data()+k,inv);
 }
 for(int k=nv/8*8;k<nv;k++){if(!blocks[k/8])continue;
  float x=px[k]-eye[0],y=py[k]-eye[1],z=pz[k]-eye[2];float X=mdot(axes,x,y,z),Y=mdot(axes+3,x,y,z),D=mdot(axes+6,x,y,z);
  cx[k]=X;cy[k]=Y;cd[k]=D;int m=0;if(D<nearp)m|=1;if(X<-frx*D)m|=2;if(X>frx*D)m|=4;if(Y<-fry*D)m|=8;if(Y>fry*D)m|=16;masks[k]=m;
  float inv=1.f/std::max(D,nearp);qx[k]=std::fma(focal*X,inv,hw);qy[k]=std::fma(focal*Y,inv,hh);qz[k]=inv;
 }
 // Parallel near clipping in contiguous source-face ranges; concatenate in
 // original triangle order to preserve strict depth tie behavior.
 static std::vector<QLocal> locals;locals.resize(workers);
 #pragma omp parallel num_threads(workers)
 {
  int th=omp_get_thread_num(),nth=omp_get_num_threads();auto& L=locals[th];L.inds.clear();L.extra.clear();
  for(int part=0;part<nparts;part++)if(active[part])
  for(int k=std::max(ranges[4*part+2],int((int64_t)nf*th/nth));k<std::min(ranges[4*part+3],int((int64_t)nf*(th+1)/nth));k++){
   uint32_t a=faces[k*3],b=faces[k*3+1],c=faces[k*3+2];
   if(masks[a]&masks[b]&masks[c])continue;
   if(!((masks[a]|masks[b]|masks[c])&1)){L.inds.push_back(a);L.inds.push_back(b);L.inds.push_back(c);continue;}
   uint32_t in[3]={a,b,c},out[5];int n=0;
   for(int j=0;j<3;j++){
    uint32_t t=in[j],u=in[(j+1)%3];bool ai=cd[t]>=nearp,bi=cd[u]>=nearp;if(ai)out[n++]=t;
    if(ai!=bi){
     float f=(nearp-cd[t])/(cd[u]-cd[t]);float X=cx[t]+(cx[u]-cx[t])*f,Y=cy[t]+(cy[u]-cy[t])*f,inv=1.f/nearp;
     QV q{std::fma(focal*X,inv,hw),std::fma(focal*Y,inv,hh),inv,{},{},mat[t]};
     for(int k0=0;k0<3;k0++){q.c[k0]=shaded[t*3+k0]+f*(shaded[u*3+k0]-shaded[t*3+k0]);q.n[k0]=normals[t*3+k0]+f*(normals[u*3+k0]-normals[t*3+k0]);}
     out[n++]=nv+L.extra.size();L.extra.push_back(q);
    }
   }
   for(int j=1;j+1<n;j++){L.inds.push_back(out[0]);L.inds.push_back(out[j]);L.inds.push_back(out[j+1]);}
  }
 }
 std::vector<size_t> offs(workers+1),coffs(workers+1);
 for(int t=0;t<workers;t++){offs[t+1]=offs[t]+locals[t].inds.size();coffs[t+1]=coffs[t]+locals[t].extra.size();}
 qx.resize(nv+coffs.back());qy.resize(nv+coffs.back());qz.resize(nv+coffs.back());
 static std::vector<uint32_t> inds,ids;static std::vector<QV> extra;
 inds.resize(offs.back());extra.resize(coffs.back());ids.resize((size_t)W*H);
 #pragma omp parallel for num_threads(workers)
 for(int t=0;t<workers;t++){
  auto &L=locals[t];
  for(size_t i=0;i<L.inds.size();i++){uint32_t j=L.inds[i];inds[offs[t]+i]=j<nv?j:j+coffs[t];}
  for(size_t i=0;i<L.extra.size();i++){auto&q=L.extra[i];size_t k=nv+coffs[t]+i;qx[k]=q.x;qy[k]=q.y;qz[k]=q.z;extra[coffs[t]+i]=q;}
 }
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){zz[j]=-std::numeric_limits<float>::infinity();ids[j]=0;}
 tiled_draw(W,H,qx.data(),qy.data(),qz.data(),inds.data(),int(inds.size()/3),zz,ids.data(),workers,32);

 // Shared original tiled depth/ownership pass, followed by perspective-correct final-pixel shading.
 // Forest has no image textures or alpha materials. This specializes the Stage 2 lighting model
 // to opaque static vertex colors and two materials, and preserves the archived sky/haze.
 static std::vector<float> lut(4097);
 static bool ready=false;
 if(!ready){for(int i=0;i<=4096;i++)lut[i]=std::pow(float(i)/4096,1.f/2.2f)*255;ready=true;}
 const V3 sun=norm3({-.55f,-.75f,.92f}), fill=norm3({.6f,.3f,.85f});
 const V3 vright={axes[0],axes[1],axes[2]},vdown={axes[3],axes[4],axes[5]},vforward={axes[6],axes[7],axes[8]},origin={eye[0],eye[1],eye[2]};
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){
  if(!ids[j]){float k=float(j/W)/float(H);im[j*3]=uint8_t(185+32*k);im[j*3+1]=uint8_t(211+18*k);im[j*3+2]=uint8_t(221+11*k);continue;}
  uint32_t a=inds[3*(ids[j]-1)],b=inds[3*(ids[j]-1)+1],c=inds[3*(ids[j]-1)+2];
  float ax=qx[a]-.5f,ay=qy[a]-.5f,bx=qx[b]-qx[a],by=qy[b]-qy[a],cx_=qx[c]-qx[a],cy_=qy[c]-qy[a],det=bx*cy_-cx_*by;
  float dx=float(j%W)-ax,dy=float(j/W)-ay,u=(dx*cy_-dy*cx_)/det,v=(dy*bx-dx*by)/det,t=1-u-v;
  t*=qz[a];u*=qz[b];v*=qz[c];float iw=1.f/(t+u+v);t*=iw;u*=iw;v*=iw;
  auto getc=[&](uint32_t id,int k){return id<nv?shaded[3*id+k]:extra[id-nv].c[k];};
  auto getn=[&](uint32_t id,int k){return id<nv?normals[3*id+k]:extra[id-nv].n[k];};
  V3 n=norm3({t*getn(a,0)+u*getn(b,0)+v*getn(c,0),t*getn(a,1)+u*getn(b,1)+v*getn(c,1),t*getn(a,2)+u*getn(b,2)+v*getn(c,2)});
  float dist=1.f/zz[j];
  V3 rel=mul3(add3(vforward,add3(mul3(vright,(float(j%W)+.5f-hw)/focal),mul3(vdown,(float(j/W)+.5f-hh)/focal))),dist);
  V3 point=add3(origin,rel),view=norm3(mul3(rel,-1));
  if(dot3(n,view)<0)n=mul3(n,-1);
  uint8_t m=a<nv?mat[a]:extra[a-nv].mat;
  float spec=matparams[2*m],shin=matparams[2*m+1];
  float amb=.10f+.18f*clampf(n.z*.5f+.5f),dif0=std::max(0.f,dot3(n,sun)),dif1=std::max(0.f,dot3(n,fill));
  float vis=dif0>0?shadowvis(point,n,shadow_size,sp,shadow):1.f;
  float gl0=dif0>0&&vis>0?spec*std::pow(std::max(0.f,dot3(n,norm3(add3(view,sun)))),shin)*vis:0.f;
  float gl1=dif1>0?spec*std::pow(std::max(0.f,dot3(n,norm3(add3(view,fill)))),shin):0.f;
  float ff=1-clampf(dot3(n,view)),rim=.13f*ff*ff*ff*ff*spec;
  const float ks[3]={1.f,.90f,.77f},kf[3]={.34f,.39f,.45f},rt[3]={.76f,.86f,1.f};
  float haze=std::clamp((dist-3.5f)*fog,0.f,.55f);haze*=haze*(3-2*haze);
  const float fogc[3]={181,206,207};
  for(int k=0;k<3;k++){
    float base=t*getc(a,k)+u*getc(b,k)+v*getc(c,k);
    float lit=base*amb+(base*dif0*vis+gl0)*ks[k]+(base*dif1+gl1)*kf[k]+rim*rt[k];
    float ex=lit-.62f,tone=ex>0?.62f+.38f*ex/(.38f+ex):lit;
    float display=lut[std::min(4096,std::max(0,int(clampf(tone)*4096+.5f)))];
    im[j*3+k]=(uint8_t)std::clamp(display*(1-haze)+fogc[k]*haze+.5f,0.f,255.f);
  }
 }
 return int(inds.size()/3);
}


static inline float priority_shadow(V3 p,V3 n,int size,const float*sp,const float*depth,float lod){
 if(size<=0)return 1.f;
 float scale=sp[11];p=add3(p,mul3(n,1.1f/scale));
 float x=(dot3(p,{sp[0],sp[1],sp[2]})-sp[9])*scale+size*.5f;
 float y=(sp[10]-dot3(p,{sp[3],sp[4],sp[5]}))*scale+size*.5f;
 if(x<1||x>=size-2||y<1||y>=size-2)return 1.f;
 float d=dot3(p,{sp[6],sp[7],sp[8]})+.55f/scale;int a=int(x),b=int(y);
 float fx=x-a,fy=y-b;const float *row=depth+(b-1)*size+a-1;
 // Four-sample bilinear center near the same footprint; continuous distance transition.
 float fast=0;
 if(lod>0){
  float s0=(1-fx)*(d>=row[size+1])+fx*(d>=row[size+2]);
  float s1=(1-fx)*(d>=row[2*size+1])+fx*(d>=row[2*size+2]);
  fast=s0*(1-fy)+s1*fy;
  if(lod>=1.f)return fast;
 }
 const __m128 q=_mm_set1_ps(d),w=_mm_setr_ps(1-fx,1,1,fx);
 auto line=[&](const float* r){return _mm_and_ps(_mm_cmpge_ps(q,_mm_loadu_ps(r)),w);};
 __m128 z=_mm_mul_ps(line(row),_mm_set1_ps(1-fy));
 z=_mm_add_ps(z,line(row+size));z=_mm_add_ps(z,line(row+2*size));
 z=_mm_add_ps(z,_mm_mul_ps(line(row+3*size),_mm_set1_ps(fy)));
 z=_mm_hadd_ps(z,z);z=_mm_hadd_ps(z,z);
 float full=_mm_cvtss_f32(z)/9.f;
 return full+(fast-full)*lod;
}
extern "C" int perspective_priority(int W,int H,int nv,int nf,const float* pos,const uint32_t* faces,const float* shaded,const float* eye,const float* axes,float focal,float nearp,float fog,uint8_t* im,float* zz,int workers,const float* normals,const uint8_t* mat,const float* matparams,int shadow_size,const float* sp,const float* shadow,int nparts,const int* ranges,const float* bounds,int adaptive,float lod_near,float lod_far){
 const float *px=pos,*py=pos+nv,*pz=pos+2*nv;
 static std::vector<float> cx,cy,cd,qx,qy,qz;
 static std::vector<int> masks;
 cx.resize(nv);cy.resize(nv);cd.resize(nv);qx.resize(nv);qy.resize(nv);qz.resize(nv);masks.resize(nv);
 float hw=W*.5f,hh=H*.5f,frx=hw/focal,fry=hh/focal;
 static std::vector<uint8_t> active,blocks;active.assign(nparts,1);blocks.assign((nv+7)/8,0);
 for(int k=0;k<nparts;k++){
   int common=31;
   const float* b=bounds+6*k;
   for(int j=0;j<8;j++){
     float x=b[(j&1)?3:0]-eye[0],y=b[(j&2)?4:1]-eye[1],z=b[(j&4)?5:2]-eye[2];
     float X=mdot(axes,x,y,z),Y=mdot(axes+3,x,y,z),D=mdot(axes+6,x,y,z);
     int m=0;if(D<nearp-.0001f)m|=1;
     if(X<-frx*D-.001f)m|=2;if(X>frx*D+.001f)m|=4;
     if(Y<-fry*D-.001f)m|=8;if(Y>fry*D+.001f)m|=16;
     common&=m;
   }
   if(common){active[k]=0;continue;}
   int a=ranges[4*k]/8,b0=(ranges[4*k+1]+7)/8;
   std::fill(blocks.begin()+a,blocks.begin()+b0,uint8_t(1));
 }
 // A vertex SIMD block spanning two adjacent modules remains enabled if either is visible.
 
 auto dotv=[](__m256 x,__m256 y,__m256 z,const float*m){return _mm256_fmadd_ps(z,_mm256_set1_ps(m[2]),_mm256_fmadd_ps(y,_mm256_set1_ps(m[1]),_mm256_mul_ps(x,_mm256_set1_ps(m[0]))));};
 auto fp=_mm256_set1_ps(focal),nearv=_mm256_set1_ps(nearp),one=_mm256_set1_ps(1.f);
 auto cmpbit=[](__m256 mask,int bit){return _mm256_and_si256(_mm256_castps_si256(mask),_mm256_set1_epi32(bit));};
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int i=0;i<nv/8;i++){
  if(!blocks[i])continue;int k=8*i;
  auto x=_mm256_sub_ps(_mm256_loadu_ps(px+k),_mm256_set1_ps(eye[0])),y=_mm256_sub_ps(_mm256_loadu_ps(py+k),_mm256_set1_ps(eye[1])),z=_mm256_sub_ps(_mm256_loadu_ps(pz+k),_mm256_set1_ps(eye[2]));
  auto X=dotv(x,y,z,axes),Y=dotv(x,y,z,axes+3),D=dotv(x,y,z,axes+6);
  _mm256_storeu_ps(cx.data()+k,X);_mm256_storeu_ps(cy.data()+k,Y);_mm256_storeu_ps(cd.data()+k,D);
  auto xd=_mm256_mul_ps(_mm256_set1_ps(frx),D),yd=_mm256_mul_ps(_mm256_set1_ps(fry),D);
  auto m=cmpbit(_mm256_cmp_ps(D,nearv,_CMP_LT_OQ),1);
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,_mm256_sub_ps(_mm256_setzero_ps(),xd),_CMP_LT_OQ),2));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(X,xd,_CMP_GT_OQ),4));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,_mm256_sub_ps(_mm256_setzero_ps(),yd),_CMP_LT_OQ),8));
  m=_mm256_or_si256(m,cmpbit(_mm256_cmp_ps(Y,yd,_CMP_GT_OQ),16));_mm256_storeu_si256((__m256i*)(masks.data()+k),m);
  auto inv=_mm256_div_ps(one,_mm256_max_ps(D,nearv));
  _mm256_storeu_ps(qx.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,X),inv,_mm256_set1_ps(hw)));
  _mm256_storeu_ps(qy.data()+k,_mm256_fmadd_ps(_mm256_mul_ps(fp,Y),inv,_mm256_set1_ps(hh)));
  _mm256_storeu_ps(qz.data()+k,inv);
 }
 for(int k=nv/8*8;k<nv;k++){if(!blocks[k/8])continue;
  float x=px[k]-eye[0],y=py[k]-eye[1],z=pz[k]-eye[2];float X=mdot(axes,x,y,z),Y=mdot(axes+3,x,y,z),D=mdot(axes+6,x,y,z);
  cx[k]=X;cy[k]=Y;cd[k]=D;int m=0;if(D<nearp)m|=1;if(X<-frx*D)m|=2;if(X>frx*D)m|=4;if(Y<-fry*D)m|=8;if(Y>fry*D)m|=16;masks[k]=m;
  float inv=1.f/std::max(D,nearp);qx[k]=std::fma(focal*X,inv,hw);qy[k]=std::fma(focal*Y,inv,hh);qz[k]=inv;
 }
 // Parallel near clipping in contiguous source-face ranges; concatenate in
 // original triangle order to preserve strict depth tie behavior.
 static std::vector<QLocal> locals;locals.resize(workers);
 #pragma omp parallel num_threads(workers)
 {
  int th=omp_get_thread_num(),nth=omp_get_num_threads();auto& L=locals[th];L.inds.clear();L.extra.clear();
  for(int part=0;part<nparts;part++)if(active[part])
  for(int k=std::max(ranges[4*part+2],int((int64_t)nf*th/nth));k<std::min(ranges[4*part+3],int((int64_t)nf*(th+1)/nth));k++){
   uint32_t a=faces[k*3],b=faces[k*3+1],c=faces[k*3+2];
   if(masks[a]&masks[b]&masks[c])continue;
   if(!((masks[a]|masks[b]|masks[c])&1)){L.inds.push_back(a);L.inds.push_back(b);L.inds.push_back(c);continue;}
   uint32_t in[3]={a,b,c},out[5];int n=0;
   for(int j=0;j<3;j++){
    uint32_t t=in[j],u=in[(j+1)%3];bool ai=cd[t]>=nearp,bi=cd[u]>=nearp;if(ai)out[n++]=t;
    if(ai!=bi){
     float f=(nearp-cd[t])/(cd[u]-cd[t]);float X=cx[t]+(cx[u]-cx[t])*f,Y=cy[t]+(cy[u]-cy[t])*f,inv=1.f/nearp;
     QV q{std::fma(focal*X,inv,hw),std::fma(focal*Y,inv,hh),inv,{},{},mat[t]};
     for(int k0=0;k0<3;k0++){q.c[k0]=shaded[t*3+k0]+f*(shaded[u*3+k0]-shaded[t*3+k0]);q.n[k0]=normals[t*3+k0]+f*(normals[u*3+k0]-normals[t*3+k0]);}
     out[n++]=nv+L.extra.size();L.extra.push_back(q);
    }
   }
   for(int j=1;j+1<n;j++){L.inds.push_back(out[0]);L.inds.push_back(out[j]);L.inds.push_back(out[j+1]);}
  }
 }
 std::vector<size_t> offs(workers+1),coffs(workers+1);
 for(int t=0;t<workers;t++){offs[t+1]=offs[t]+locals[t].inds.size();coffs[t+1]=coffs[t]+locals[t].extra.size();}
 qx.resize(nv+coffs.back());qy.resize(nv+coffs.back());qz.resize(nv+coffs.back());
 static std::vector<uint32_t> inds,ids;static std::vector<QV> extra;
 inds.resize(offs.back());extra.resize(coffs.back());ids.resize((size_t)W*H);
 #pragma omp parallel for num_threads(workers)
 for(int t=0;t<workers;t++){
  auto &L=locals[t];
  for(size_t i=0;i<L.inds.size();i++){uint32_t j=L.inds[i];inds[offs[t]+i]=j<nv?j:j+coffs[t];}
  for(size_t i=0;i<L.extra.size();i++){auto&q=L.extra[i];size_t k=nv+coffs[t]+i;qx[k]=q.x;qy[k]=q.y;qz[k]=q.z;extra[coffs[t]+i]=q;}
 }
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){zz[j]=-std::numeric_limits<float>::infinity();ids[j]=0;}
 tiled_draw(W,H,qx.data(),qy.data(),qz.data(),inds.data(),int(inds.size()/3),zz,ids.data(),workers,32);

 // Shared original tiled depth/ownership pass, followed by perspective-correct final-pixel shading.
 // Forest has no image textures or alpha materials. This specializes the Stage 2 lighting model
 // to opaque static vertex colors and two materials, and preserves the archived sky/haze.
 static std::vector<float> lut(4097);
 static bool ready=false;
 if(!ready){for(int i=0;i<=4096;i++)lut[i]=std::pow(float(i)/4096,1.f/2.2f)*255;ready=true;}
 const V3 sun=norm3({-.55f,-.75f,.92f}), fill=norm3({.6f,.3f,.85f});
 const V3 vright={axes[0],axes[1],axes[2]},vdown={axes[3],axes[4],axes[5]},vforward={axes[6],axes[7],axes[8]},origin={eye[0],eye[1],eye[2]};
 #pragma omp parallel for num_threads(workers) schedule(static)
 for(int j=0;j<W*H;j++){
  if(!ids[j]){float k=float(j/W)/float(H);im[j*3]=uint8_t(185+32*k);im[j*3+1]=uint8_t(211+18*k);im[j*3+2]=uint8_t(221+11*k);continue;}
  uint32_t a=inds[3*(ids[j]-1)],b=inds[3*(ids[j]-1)+1],c=inds[3*(ids[j]-1)+2];
  float ax=qx[a]-.5f,ay=qy[a]-.5f,bx=qx[b]-qx[a],by=qy[b]-qy[a],cx_=qx[c]-qx[a],cy_=qy[c]-qy[a],det=bx*cy_-cx_*by;
  float dx=float(j%W)-ax,dy=float(j/W)-ay,u=(dx*cy_-dy*cx_)/det,v=(dy*bx-dx*by)/det,t=1-u-v;
  t*=qz[a];u*=qz[b];v*=qz[c];float iw=1.f/(t+u+v);t*=iw;u*=iw;v*=iw;
  auto getc=[&](uint32_t id,int k){return id<nv?shaded[3*id+k]:extra[id-nv].c[k];};
  auto getn=[&](uint32_t id,int k){return id<nv?normals[3*id+k]:extra[id-nv].n[k];};
  V3 n=norm3({t*getn(a,0)+u*getn(b,0)+v*getn(c,0),t*getn(a,1)+u*getn(b,1)+v*getn(c,1),t*getn(a,2)+u*getn(b,2)+v*getn(c,2)});
  float dist=1.f/zz[j];
  V3 rel=mul3(add3(vforward,add3(mul3(vright,(float(j%W)+.5f-hw)/focal),mul3(vdown,(float(j/W)+.5f-hh)/focal))),dist);
  V3 point=add3(origin,rel),view=norm3(mul3(rel,-1));
  if(dot3(n,view)<0)n=mul3(n,-1);
  uint8_t m=a<nv?mat[a]:extra[a-nv].mat;
  float spec=matparams[2*m],shin=matparams[2*m+1];
  float amb=.10f+.18f*clampf(n.z*.5f+.5f),dif0=std::max(0.f,dot3(n,sun)),dif1=std::max(0.f,dot3(n,fill));
  float lod=adaptive?clampf((dist-lod_near)/(lod_far-lod_near)):0.f;
  lod=lod*lod*(3-2*lod);
  float vis=dif0>0?priority_shadow(point,n,shadow_size,sp,shadow,lod):1.f;
  float gl0=dif0>0&&vis>0?spec*std::pow(std::max(0.f,dot3(n,norm3(add3(view,sun)))),shin)*vis:0.f;
  float gl1=dif1>0?spec*std::pow(std::max(0.f,dot3(n,norm3(add3(view,fill)))),shin):0.f;
  float ff=1-clampf(dot3(n,view)),rim=.13f*ff*ff*ff*ff*spec;
  const float ks[3]={1.f,.90f,.77f},kf[3]={.34f,.39f,.45f},rt[3]={.76f,.86f,1.f};
  float haze=std::clamp((dist-3.5f)*fog,0.f,.55f);haze*=haze*(3-2*haze);
  const float fogc[3]={181,206,207};
  for(int k=0;k<3;k++){
    float base=t*getc(a,k)+u*getc(b,k)+v*getc(c,k);
    float lit=base*amb+(base*dif0*vis+gl0)*ks[k]+(base*dif1+gl1)*kf[k]+rim*rt[k];
    float ex=lit-.62f,tone=ex>0?.62f+.38f*ex/(.38f+ex):lit;
    float display=lut[std::min(4096,std::max(0,int(clampf(tone)*4096+.5f)))];
    im[j*3+k]=(uint8_t)std::clamp(display*(1-haze)+fogc[k]*haze+.5f,0.f,255.f);
  }
 }
 return int(inds.size()/3);
}
