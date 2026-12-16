/* Step 03A only. Compiled in a temporary directory against the pinned renderer.
 * The lighting block and native signature are extracted verbatim by run.py.
 * Each strategy is compiled separately, with the same flags as the baseline. */
#include "render_cpu.c"
#include <stdlib.h>
#ifdef SIMD
#include <emmintrin.h>
#endif

typedef struct {
    I a, b, c, ax, ay, ux, uy, vx, vy;
    double area, ia, ib, ic;
    const double *mat;
} Setup;

API int setup_bytes(void) { return (int)sizeof(Setup); }

static inline Setup load_face(int face, const I *tri, const I *grid, const double *inv,
                              const I *ids, const double *materials) {
    I a=tri[3*face], b=tri[3*face+1], c=tri[3*face+2];
    I ax=grid[2*a], ay=grid[2*a+1];
    I ux=grid[2*b]-ax, uy=grid[2*b+1]-ay;
    I vx=grid[2*c]-ax, vy=grid[2*c+1]-ay;
    return (Setup){a,b,c,ax,ay,ux,uy,vx,vy,(double)(ux*vy-vx*uy),
                   inv[a],inv[b],inv[c],materials+6*ids[face]};
}

typedef struct { double u, v, w; } Weights;

static inline Weights scalar(const Setup *s, I x, I dy) {
    I dx=16*x+8-s->ax;
    double b1=(dx*s->vy-dy*s->vx)/s->area, b2=(dy*s->ux-dx*s->uy)/s->area;
    double u=(1-b1-b2)*s->ia, v=b1*s->ib, w=b2*s->ic;
    double total=u+v+w;
    return (Weights){u/total, v/total, w/total};
}

#ifdef SIMD
/* Keep edge products in int64 until conversion, then normalize two pixels at
 * once. Use division in the original order. Lighting and tails remain scalar. */
static inline void pair(const Setup *s, I x, I dy, Weights *out) {
    I dx=16*x+8-s->ax;
    I e1=dx*s->vy-dy*s->vx, e2=dy*s->ux-dx*s->uy;
    __m128d area=_mm_set1_pd(s->area);
    __m128d b1=_mm_div_pd(_mm_set_pd((double)(e1+16*s->vy), (double)e1),area);
    __m128d b2=_mm_div_pd(_mm_set_pd((double)(e2-16*s->uy), (double)e2),area);
    __m128d u=_mm_mul_pd(_mm_sub_pd(_mm_sub_pd(_mm_set1_pd(1),b1),b2),_mm_set1_pd(s->ia));
    __m128d v=_mm_mul_pd(b1,_mm_set1_pd(s->ib));
    __m128d w=_mm_mul_pd(b2,_mm_set1_pd(s->ic));
    __m128d total=_mm_add_pd(_mm_add_pd(u,v),w);
    double a[2], b[2], c[2];
    _mm_storeu_pd(a,_mm_div_pd(u,total));
    _mm_storeu_pd(b,_mm_div_pd(v,total));
    _mm_storeu_pd(c,_mm_div_pd(w,total));
    for (int i=0; i<2; ++i) out[i]=(Weights){a[i],b[i],c[i]};
}
#endif

/* ABI suffix carries validated array lengths and optional prior frame data. */
#include "signature.inc"
{
    (void)previous; (void)old_rgb; (void)keep; (void)nf;
    const Vec camera=vec(eye);
    const double rim_tint[]={.76,.86,1.}, panel_tint[]={.88,.95,1.};
#ifdef TABLE
    Setup *table = nf ? malloc((size_t)nf*sizeof(*table)) : NULL;
    if (nf && !table) return 1;
#ifdef _OPENMP
    #pragma omp parallel for num_threads(thread_count())
#endif
    for (int t=0; t<nf; ++t) table[t]=load_face(t,tri,grid,inv,ids,materials);
#endif
#ifdef _OPENMP
    #pragma omp parallel for schedule(static, 4) num_threads(thread_count())
#endif
    for (int y=0; y<height; ++y) {
#ifdef LAST
        int prior=-1;
        Setup cached={0};
        I row_dy=0;
#elif defined(MATERIAL)
        I material_id=-1;
        double constants[6]={0};
#endif
        for (int x=0; x<width;) {
            int index=y*width+x, face=winner[index];
            if (face < 0) {
                for (int k=0; k<3; ++k) rgb[3*index+k]=sky[3*y+k];
#ifdef LAST
                prior=-1;
#endif
                ++x;
                continue;
            }
#ifdef REUSE
            if (keep && keep[face] && previous[index]==face) {
                for (int k=0; k<3; ++k) rgb[3*index+k]=old_rgb[3*index+k];
                ++x;
                continue;
            }
#endif
            int end=x+1;
#if defined(RUNS) || defined(SIMD)
            while (end<width && winner[y*width+end]==face) ++end;
#endif
#ifdef LAST
            if (prior!=face) {
                cached=load_face(face,tri,grid,inv,ids,materials);
                row_dy=16*y+8-cached.ay;
                prior=face;
            }
            const Setup *s=&cached;
            I dy=row_dy;
#else
#ifdef TABLE
            const Setup *s=table+face;
#else
            Setup current=load_face(face,tri,grid,inv,ids,materials);
            const Setup *s=&current;
#endif
            I dy=16*y+8-s->ay;
#endif
#ifdef MATERIAL
            if (material_id!=ids[face]) {
                material_id=ids[face];
                for (int k=0; k<6; ++k) constants[k]=s->mat[k];
            }
            const double *m=constants;
#else
            const double *m=s->mat;
#endif
            I a=s->a, b=s->b, c=s->c;
            while (x<end) {
                Weights q[2];
                int lanes=1;
#ifdef SIMD
                if (end-x>=2) {
                    lanes=2;
                    pair(s,x,dy,q);
                } else
#endif
                q[0]=scalar(s,x,dy);
                for (int lane=0; lane<lanes; ++lane) {
                    double u=q[lane].u, v=q[lane].v, w=q[lane].w;
                    uint8_t *dst=rgb+3*(y*width+x+lane);
                    #include "lighting.inc"
                }
                x+=lanes;
            }
        }
    }
#ifdef TABLE
    free(table);
#endif
    return 0;
}
