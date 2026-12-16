/* Optional fast paths for retained orbit previews. Only staging buffers are
 * written here. Projection and rasterization still use render_cpu.c. */
#include <math.h>
#include <stdint.h>
#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

/* Matrices are multiplied in NumPy with the same ordering as the scalar path.
 * Finish each translation and measure the exact bounds in one pass. */
API int orbit_translate_v1(int nv, int count, const int64_t *ranges,
                           const double *offsets, double *points, double *bounds) {
    for (int i=0; i<count; ++i) {
        int64_t first=ranges[2*i], end=ranges[2*i+1];
        if (first<0 || end<=first || end>nv) return 1;
        double *lo=bounds+6*i, *hi=lo+3;
        for (int k=0; k<3; ++k) { lo[k]=INFINITY; hi[k]=-INFINITY; }
        for (int64_t j=first; j<end; ++j) {
            for (int k=0; k<3; ++k) {
                double x=points[3*j+k]+offsets[3*i+k];
                if (!isfinite(x)) return 1;
                points[3*j+k]=x;
                if (x<lo[k]) lo[k]=x;
                if (x>hi[k]) hi[k]=x;
            }
        }
    }
    return 0;
}

/* Smooth, non-emissive, one-sided vertices only. Keep the same reductions
 * as numpy.linalg.norm and the three-component einsum in cpu3d.dot. */
API int orbit_light_v1(int nv, int n, const int64_t *src, const double *world,
                       const double *rotated, const double *albedo,
                       const double *spec, const double *sun, const double *energy,
                       double *staged) {
    const double sky[3]={.30,.33,.40}, ground[3]={.12,.10,.09};
    for (int i=0; i<n; ++i) {
        if (src[i]<0 || src[i]>=nv) return 1;
        const double *a=rotated+3*(int64_t)i;
        double *out=staged+10*(int64_t)i;
        double length=sqrt(a[0]*a[0]+a[1]*a[1]+a[2]*a[2]);
        if (length<1e-12) length=1e-12;
        for (int k=0; k<3; ++k) {
            out[k]=world[3*src[i]+k];
            out[3+k]=a[k]/length;
        }
        double hemi=out[4]*.5+.5;
        double diffuse=(out[3]*sun[0]+out[5]*sun[2])+out[4]*sun[1];
        if (diffuse<0) diffuse=0;
        for (int k=0; k<3; ++k) {
            double value=ground[k]+(sky[k]-ground[k])*hemi+energy[k]*diffuse;
            out[6+k]=albedo[3*(int64_t)i+k]*value;
        }
        out[9]=diffuse>0 ? spec[i] : 0;
        for (int k=0; k<10; ++k) if (!isfinite(out[k])) return 1;
    }
    return 0;
}

/* Rebuild normals only in disjoint ranges owned by moving instances. Keep
 * build()'s three accumulation passes, including repeated and zero-area faces.
 * The output face buffer doubles as scratch until the last accumulation. */
static void normalize3(double *v) {
    double length = sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2]);
    if (length < 1e-12) length = 1e-12;
    for (int k=0; k<3; ++k) v[k] /= length;
}

API int motion_normals_v1(int64_t nv, int64_t nf, int64_t count, const int64_t *ranges,
                          const double *v, const int64_t *faces, double *normals,
                          double *flat, int need_flat) {
    for (int64_t i=0; i<count; ++i) {
        const int64_t *r = ranges+4*i;
        int64_t a=r[0], b=r[1], first=r[2], end=r[3];
        if (a<0 || a>b || b>nv || first<0 || first>end || end>nf) return 1;
        for (int64_t j=3*a; j<3*b; ++j) normals[j]=0;
        for (int64_t j=first; j<end; ++j) {
            const int64_t *f=faces+3*j;
            for (int k=0; k<3; ++k) if (f[k]<a || f[k]>=b) return 1;
            const double *p=v+3*f[0], *q=v+3*f[1], *s=v+3*f[2];
            double ux=q[0]-p[0], uy=q[1]-p[1], uz=q[2]-p[2];
            double vx=s[0]-p[0], vy=s[1]-p[1], vz=s[2]-p[2];
            flat[3*j]=uy*vz-uz*vy;
            flat[3*j+1]=uz*vx-ux*vz;
            flat[3*j+2]=ux*vy-uy*vx;
        }
        for (int col=0; col<3; ++col)
            for (int64_t j=first; j<end; ++j) {
                double *n=normals+3*faces[3*j+col];
                for (int k=0; k<3; ++k) n[k]+=flat[3*j+k];
            }
        for (int64_t j=a; j<b; ++j) normalize3(normals+3*j);
        if (need_flat) for (int64_t j=first; j<end; ++j) normalize3(flat+3*j);
    }
    return 0;
}
