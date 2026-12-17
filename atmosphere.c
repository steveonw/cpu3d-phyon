// Volumetric lighting adapted from alparn/cpu3d lighting.js. See LICENSE-cpu3d.
// The caller supplies the frame's camera, colors and light transform in p.
// All scratch is per call. Only disjoint pairs of output rows are written.
#include <stdint.h>
#include <math.h>
#include <stdlib.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

enum { ECONOMY=1, BALANCED, HIGH, REFERENCE };
enum { EYE=0, RIGHT=3, UP=6, FORWARD=9, LIGHT=12, SM_R=15, SM_U=18,
       OX=21, OY=22, SCALE=23, COLOR=24, RAY=27, DENSITY=30, RAYS=31,
       WIDTH=32, SPEED=33, FAR_D=34, TIME=35, FRAME=36 };

static inline double mix(double a, double b, double t) { return a+(b-a)*t; }
static inline double smooth(double t) { return t*t*(3-2*t); }
static inline double lattice(uint32_t x, uint32_t y, uint32_t z) {
    uint32_t h=x*73856093u ^ y*19349663u ^ z*83492791u;
    h=(h^(h>>15))*2246822519u;
    return (h^(h>>13))/2147483648.-1.;
}

static inline double plane(uint32_t x, uint32_t y, uint32_t z, double u, double v) {
    return mix(mix(lattice(x,y,z),lattice(x+1,y,z),u),
               mix(lattice(x,y+1,z),lattice(x+1,y+1,z),u),v);
}

typedef struct {
    int w, h;
    int64_t x0, y0;
    double *cells;
    float *pattern;
} Grid;

// The third noise coordinate is constant for a draw. Interpolate it once
// per lattice point. Fall back to direct evaluation outside the bounded grid.
static inline double noise(const Grid *g, double x, double y, double z) {
    int64_t a=(int64_t)floor(x), b=(int64_t)floor(y);
    double u=smooth(x-a), v=smooth(y-b);
    if (g->cells) {
        int64_t i=a-g->x0, j=b-g->y0;
        if (i>=0 && i<g->w-1 && j>=0 && j<g->h-1) {
            const double *r=g->cells+j*g->w+i;
            return mix(mix(r[0],r[1],u),mix(r[g->w],r[g->w+1],u),v);
        }
    }
    int64_t k=(int64_t)floor(z);
    return mix(plane(a,b,k,u,v),plane(a,b,k+1,u,v),smooth(z-k));
}

static void prepare(Grid *g, double x, double y, double r, double t, int balanced) {
    if (r>64) return;
    g->x0=(int64_t)floor(x-r)-1;
    g->y0=(int64_t)floor(y-.6*r)-1;
    g->w=(int)ceil(2*r)+5;
    g->h=(int)ceil(1.2*r)+5;
    g->cells=malloc(g->w*g->h*sizeof(double));
    if (!g->cells) return;
    int64_t k=(int64_t)floor(t*.4);
    for (int j=0;j<g->h;j++) for (int i=0;i<g->w;i++) {
        uint32_t a=g->x0+i, b=g->y0+j;
        g->cells[j*g->w+i]=mix(lattice(a,b,k),lattice(a,b,k+1),smooth(t*.4-k));
    }
    if (!balanced) return;
    int w=(g->w-1)*8, h=(g->h-1)*8;
    g->pattern=malloc(w*h*sizeof(float));
    if (!g->pattern) return;
#ifdef _OPENMP
#pragma omp parallel for schedule(static)
#endif
    for (int j=0;j<h;j++) for (int i=0;i<w;i++) {
        double a=g->x0+i/8., b=g->y0+j/8.;
        g->pattern[j*w+i]=noise(g,a,b,t*.4)*.8+sin((a-t)*2.3-t*1.3+(b/.6)*.7)*.1;
    }
}

// Small tables for range reduction. Correct the residual with a polynomial.
// Use the system functions for reference mode and out-of-table arguments.
static inline double wave(const double *tab, double x) {
    if (!tab || fabs(x)>1e5) return sin(x);
    const double tau=6.28318530717958647692;
    int n=(int)nearbyint(x*(512/tau));
    double r=x-n*(tau/512), q=r*r;
    return tab[n&511]*(1+q*(-.5+q/24))+
           tab[512+(n&511)]*r*(1+q*(-1./6+q/120));
}

static inline double fade(const double *tab, double x) {
    if (!tab || !(x>=0 && x<16)) return exp(-x);
    int i=(int)(64*x);
    double r=i/64.-x;
    return tab[1024+i]*(1+r*(1+r*(.5+r*(1./6+r*(1./24+r/120)))));
}

static inline double beam(const Grid *g, const double *tab, double u, double v, double t) {
    if (g->pattern) {
        int w=(g->w-1)*8, h=(g->h-1)*8;
        double x=(u+t-g->x0)*8, y=(v*.6-g->y0)*8;
        if (x>=0 && x<w-1 && y>=0 && y<h-1) {
            int i=(int)x,j=(int)y;
            const float *r=g->pattern+j*w+i;
            return mix(mix(r[0],r[1],x-i),mix(r[w],r[w+1],x-i),y-j);
        }
    }
    double n=noise(g,u+t,v*.6,t*.4);
    if (n<-.026) return 0; // Even the largest possible sine cannot reach .08.
    return n*.8+wave(tab,u*2.3-t*1.3+v*.7)*.1;
}

static inline double dot(const double *a, double x, double y, double z) {
    return a[0]*x+a[1]*y+a[2]*z;
}

API int atmosphere_v1(int mode, int w, int h, int size, int steps,
        const double *p, const float *col, const float *row, const float *depth,
        const double *shadow, const double *tables, uint8_t *rgb) {
    if (w<1 || h<1 || w>16384 || h>16384 || size<0 || size>16384 ||
        steps<1 || steps>10 || mode<ECONOMY || mode>REFERENCE) return -1;
    for (int i=0;i<37;i++) if (!isfinite(p[i])) return -1;
    double t=p[TIME]*p[SPEED], far=p[FAR_D], dens=p[DENSITY]/10;
    if (p[WIDTH]<.01 || !(far>0 && far<=1e5) || fabs(t)>1e12 ||
        p[FRAME]<0 || p[FRAME]>63 || dens<0 || dens>2 || p[RAYS]<0 || p[RAYS]>4) return -1;
    for (int i=0;i<15;i++) if (fabs(p[i])>(i<3 ? 1e12 : 1.01)) return -1;
    const double *L=p+LIGHT, *tab=mode==REFERENCE ? NULL : tables;
    double norm=hypot(L[0],L[2]);
    if (!norm) norm=1; // Overhead light has zero lateral axes in the original.
    double bx=-L[2]/norm, bz=L[0]/norm;
    double cx=L[1]*bz, cy=L[2]*bx-L[0]*bz, cz=-L[1]*bx;
    double inv=1/p[WIDTH], k=mode==ECONOMY ? 0 : p[RAYS]*dens*1.4;
    double shift=p[FRAME]*5.588238;
    Grid g={0};
    if (tab && k>0)
        prepare(&g,(p[0]*bx+p[2]*bz)*inv+t,(p[0]*cx+p[1]*cy+p[2]*cz)*inv*.6,
                far*inv,t,mode==BALANCED);
#ifdef _OPENMP
#pragma omp parallel for schedule(static)
#endif
    for (int y=0;y<h;y+=2) {
        int endY=y+2<h ? y+2 : h;
        double ry=(row[y]+(double)row[endY-1])*.5;
        for (int x=0;x<w;x+=2) {
            int endX=x+2<w ? x+2 : w;
            double rx=(col[x]+(double)col[endX-1])*.5;
            double dist[4],acc[11]={0},dmax=0;
            for (int j=y;j<endY;j++) for (int i=x;i<endX;i++) {
                double iw=depth[j*w+i], u=col[i], v=row[j];
                double d=iw==0 ? far : fmin(far,sqrt(u*u+v*v+1)/iw);
                dist[2*(j-y)+i-x]=d;
                if (d>dmax) dmax=d;
            }
            if (k>0 && dmax>0) {
                double vl=1/sqrt(rx*rx+ry*ry+1);
                double dx=(p[FORWARD]+p[RIGHT]*rx+p[UP]*ry)*vl;
                double dy=(p[10]+p[4]*rx+p[7]*ry)*vl;
                double dz=(p[11]+p[5]*rx+p[8]*ry)*vl;
                double f=.06711056*(x/2+shift)+.00583715*(y/2+shift);
                double jitter=52.9829189*(f-floor(f));
                jitter-=floor(jitter);
                for (int s=0;s<steps;s++) {
                    double u0=(double)s/steps, u1=(double)(s+1)/steps, us=(s+jitter)/steps;
                    double d=dmax*us*us, len=dmax*(u1*u1-u0*u0);
                    double X=p[0]+dx*d, Y=p[1]+dy*d, Z=p[2]+dz*d;
                    double u=(X*bx+Z*bz)*inv, v=(X*cx+Y*cy+Z*cz)*inv;
                    double n=beam(&g,tab,u,v,t);
                    acc[s+1]=acc[s];
                    if (n<=.08) continue;
                    if (size) {
                        double a=(dot(p+SM_R,X,Y,Z)-p[OX])*p[SCALE];
                        double b=(dot(p+SM_U,X,Y,Z)-p[OY])*p[SCALE];
                        if (a>=0 && a<size && b>=0 && b<size &&
                            dot(L,X,Y,Z)<shadow[(int)b*size+(int)a]-.05) continue;
                    }
                    acc[s+1]+=(n-.08)*2.2*fade(tab,dens*d)*len;
                }
            }
            // Stop each pixel at its own depth, including thin foreground blades.
            for (int j=y;j<endY;j++) for (int i=x;i<endX;i++) {
                double d=dist[2*(j-y)+i-x], shaft=0;
                if (k>0 && dmax>0) {
                    double idx=steps*sqrt(d/dmax);
                    int s=idx>=steps ? steps-1 : (int)idx;
                    shaft=mix(acc[s],acc[s+1],idx-s)*k;
                }
                double fe=1-fade(tab,dens*d), kk=shaft>0 ? 1-fade(tab,shaft) : 0;
                uint8_t *pixel=rgb+3*(j*w+i);
                for (int ch=0;ch<3;ch++) {
                    double value=mix(mix(pixel[ch],p[COLOR+ch]*255,fe),p[RAY+ch]*255,kk);
                    pixel[ch]=(uint8_t)fmin(255,fmax(0,value));
                }
            }
        }
    }
    free(g.cells);
    free(g.pattern);
    return 0;
}
